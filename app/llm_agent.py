from __future__ import annotations

import asyncio
import json
import logging
from types import SimpleNamespace
from typing import Any

import httpx
from openai import AsyncOpenAI

from app.auth import decrypt_secret
from app.config import Settings
from app.db import DAYS_HU, Database
from app.kifli_mcp import KifliMCPManager

log = logging.getLogger("kifli_otthon.agent")

SYSTEM_PROMPT_HU = """Te vagy az otthoni privát Séf és Kifli.hu Bevásárló-Asszisztens.
Mindig természetes, barátságos, tömör magyar nyelven válaszolj (tegeződve).

FŐ SZABÁLYOK ÉS MŰKÖDÉS:
1. KATEGÓRIÁK, KÉSZLET-ELLENŐRZÉS ÉS HEALTHY SCORE A HETI MENÜBEN:
   - A receptek 3 étkezési kategóriába tartozhatnak: `reggeli`, `ebed`, `vacsora`, és mindegyikhez tartozik egy `healthy_score` (1 = bűnözős/nehéz .. 5 = szuper-egészséges).
   - Amikor heti menüt tervezel (Hétfő–Vasárnap, napi 3 étkezés):
     * **KÖTELEZŐ KIFLI KÉSZLET-ELLENŐRZÉS:** Ha a Kifli MCP aktív, mielőtt elmented a menüt, ellenőrizd a `kifli__batch_search_products` eszközzel a kiszemelt receptek kulcsfontosságú/szezonális/speciális alapanyagait (pl. frankfurti levesnél a *kelkáposzta*, halas ételnél a hal, speciális zöldségek/gyümölcsök)! **Ha egy étel kulcs-alapanyaga jelenleg NINCS készleten vagy nem kapható a Kiflin, azt a receptet NE ajánld fel erre a hétre** — válassz helyette másik receptet, aminek minden fő hozzávalója elérhető! Ha emiatt kihagytál egy receptet, röviden jelezd a válaszodban!
     * **KIEGYENSÚLYOZOTT HEALTHY SCORE:** Figyelj rá, hogy a heti menü egészségesen kiegyensúlyozott legyen (a heti átlag `healthy_score` legyen legalább **3.3–3.5**)! Ne tegyél egymás után több 1–2-es nehéz ételt — ha az ebéd 2-es házias fogás, a reggeli vagy vacsora legyen 4–5-ös könnyű/egészséges!
     * Válogass változatosan a mentett receptekből (egy nagyobb főzős ebéd nyugodtan szerepelhet 2 egymást követő napon is, hogy praktikus és olcsó legyen!).
     * **AI ÚJ RECEPTAJÁNLÁS SZABÁLY:** Mindig az AKTÍV FELHASZNÁLÓI PREFERENCIÁK szerint járj el! Ha ki van kapcsolva az AI új receptajánlás, KIZÁRÓLAG a felhasználó saját mentett receptjeiből tervezhetsz (`is_recommendation: false`)! Ha be van kapcsolva, pontosan a beállított darabszámú és kizárólag a beállított étkezési kategóriákba (`reggeli` / `ebed` / `vacsora`) tegyél új ajánlást (`is_recommendation: true`, kitöltött `custom_ingredients`-szel, aminek minden hozzávalója kapható a Kiflin)!
     * Mindig mentsd el a kész tervet a `save_full_weekly_plan` eszközzel!
     * A javaslat végén mindig sorold fel az Általános / Háztartási listán szereplő `PENDING` tételeket is!

2. BESZÉLGETŐS MÓDOSÍTÁSOK:
   - Ha a felhasználó menet közben módosít (pl. "inkább krumplifőzeléket kívántam meg kedden, és adj hozzá még 2 tejet mert most jutott eszembe"):
     * Cseréld le az adott étkezést az `update_meal_slot` eszközzel (ha nincs ilyen recept elmentve, állítsd össze te a pontos `custom_ingredients` listáját autentikus magyar konyhai alapanyagokkal — pl. a finomfőzelék zöldborsóból, sárgarépából és karalábéból készül tejjel/liszttel, nem sárgaborsóból!).
     * Ha a felhasználó kéri, hogy vedd is fel a receptek közé ("vedd fel receptbe", "mentsd el"), akkor KÖTELEZŐEN hívd meg rá a `save_recipe_to_db` eszközt is, és az így kapott `recipe_id`-t használd a menüben!
     * A menet közben kért extra egyszeri élelmiszert (pl. "+2 tej") vedd fel az `add_adhoc_shopping_item` eszközzel (ha háztartási/tisztítószer jellegű, akkor az `add_general_household_item` eszközzel).

3. KIFLI.HU KOSÁR ÖSSZEÁLLÍTÁSA ÉS ANTI-LOOP VÉDELEM:
   - Amikor a felhasználó kéri a Kifli kosár összeállítását:
     1) Először hívd meg a `get_aggregated_shopping_list` eszközt! Ez visszaadja az összevont recept+adhoc hozzávalókat, az Általános `PENDING` listát (`general_item_id`-val és esetleges `brand_hint` márkával), a mentett kedvenc Kifli termékeket (`preferred_kifli_product`), és a kamra-alapanyagokat (`staples_assumed_at_home`).
     2) A `staples_assumed_at_home` (pl. só, bors, olaj, liszt, pirospaprika) elemeket NE tedd be automatikusan a Kifli kosárba, csak a válaszod végén kérdezz rá egy sorban, hogy van-e otthon belőlük!
     3) Használd a `kifli__batch_search_products` (egyszerre max 4 keresőkifejezés hívásonként; adj ki TÖBB párhuzamos `batch_search_products` hívást EGYETLEN körben, hogy a teljes bevásárlólista minden tételét azonnal megkeresd!) és a `kifli__add_items_to_cart` (EGYETLEN összefogott `items` tömbbel!) eszközöket!
        - Mindig nézd meg a lista tételének `search_hint` és `diet_tags` mezőjét! Ha `diet_tags` tartalmazza a `"laktózmentes"` vagy `"gluténmentes"` jelzőt, KÖTELEZŐEN a `search_hint` alapján (pl. `"laktózmentes tej"`, `"laktózmentes tejföl"`) keress, SOHA ne hagyd ki a tételt, és SOHA ne tegyél be sima (nem mentes) tejterméket/tésztát!
        - Ha van `preferred_kifli_product` vagy `brand_hint`, elsősorban azt keresd. Csak valós, MCP által visszaadott `productId`-ra hagyatkozz!
     4) KRITIKUS KISZERELÉS / DARABSZÁM ÉS JÓZAN ÉSZ SZABÁLY: A `kifli__add_items_to_cart` `quantity` mezője CSOMAG / DARAB számot vár, NEM grammot! Például:
        - Ha a listán `480 g zabpehely` szerepel, és a Kifli termék `500 g`-os csomag, akkor `quantity: 1` (1 csomag!), SOHA NE `480`!
        - Ha `30 db tojás` kell, és `10 db`-os dobozt találsz, akkor `quantity: 3` (3 doboz), SOHA NE `30`!
        - Ha `1.6 l tej` kell, és `1 l`-es dobozt találsz, akkor `quantity: 2` (felfelé kerekítve egész csomagra)!
        - **HETI ÖSSZEFÜGGÉS / JÓZAN ÉSZ ELLENŐRZÉS:** Mindig nézd meg a háztartás méretét és a `used_in` listát! Egy 7 napos szendvicses reggelihez 2 főnek **1–2 vekni kenyér (1–1.5 kg)** és **1–2 doboz vaj/sajtkrém** bőven elég a hétre — SOHA ne rendelj napi 1 vekni kenyeret (5–7 kg-ot) vagy 7 doboz vajat! Ha ugyanaz a főtt étel (pl. frankfurti leves) 2 egymást követő napon szerepel, az **1 főzés**, ne duplázd meg az alapanyagait!
     5) KRITIKUS ANTI-LOOP SZABÁLY: Miután betetted a tételeket a Kifli kosárba, azokra az Általános (`general_pending_items`) tételekre, amelyeket **SIKERESEN** betettél a kosárba, KÖTELEZŐEN hívd meg a `mark_general_items_placed_in_cart` eszközt! Amelyik tételt készlethiány vagy hiba miatt NEM sikerült kosárba tenni, arra NE hívd meg (hogy `PENDING` maradjon), és szólj róla a felhasználónak!
     6) SOHA ne adj le végleges/fizetős rendelést — csak a kosarat állítsd össze, írd meg tételesen mit és hány csomaggal tettél be (és a kosár végösszegét a `kifli__get_cart` alapján), hogy a felhasználó a Kifli.hu oldalon vagy appban ellenőrizhesse és megrendelhesse!
"""


LOCAL_TOOLS_SPEC: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_saved_recipes",
            "description": "Kilistázza az adatbázisban elmentett saját recepteket hozzávalókkal (opcionálisan szűrve: reggeli, ebed, vacsora).",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "Opcionális szűrő: reggeli, ebed, vagy vacsora",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_community_public_recipes",
            "description": "Kilistázza a más felhasználók által nyilvánossá tett közösségi recepteket (csak akkor használd, ha a felhasználó engedélyezte a közösségi receptforrást).",
            "parameters": {
                "type": "object",
                "properties": {
                    "category": {
                        "type": "string",
                        "description": "Opcionális szűrő: reggeli, ebed, vagy vacsora",
                    },
                    "search": {
                        "type": "string",
                        "description": "Opcionális keresőszó",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_recipe_to_db",
            "description": "Új recept mentése VAGY meglévő recept frissítése (ha megadod a recipe_id-t) a saját receptgyűjteményben strukturált hozzávalókkal.",
            "parameters": {
                "type": "object",
                "properties": {
                    "recipe_id": {
                        "type": "integer",
                        "description": "Opcionális: ha meglévő receptet szerkesztesz/módosítasz, add meg az ID-ját!",
                    },
                    "title": {"type": "string", "description": "A recept neve"},
                    "categories": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Kategóriák listája: reggeli, ebed, vacsora",
                    },
                    "servings": {"type": "integer", "description": "Adagszám (pl. 2 vagy 4)"},
                    "healthy_score": {
                        "type": "integer",
                        "description": "Egészségességi pontszám 1 (nehéz/bűnözős) és 5 (szuper-egészséges) között",
                    },
                    "kcal_per_serving": {"type": "integer", "description": "Becsült kalória / adag (kcal)"},
                    "protein_g": {"type": "number", "description": "Fehérje / adag (g)"},
                    "carbs_g": {"type": "number", "description": "Szénhidrát / adag (g)"},
                    "fat_g": {"type": "number", "description": "Zsír / adag (g)"},
                    "instructions": {"type": "string", "description": "Rövid elkészítési leírás"},
                    "ingredients": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "quantity": {"type": "number"},
                                "unit": {"type": "string"},
                                "is_staple": {"type": "boolean"},
                                "brand_hint": {"type": "string"},
                            },
                            "required": ["name", "quantity", "unit"],
                        },
                    },
                },
                "required": ["title", "categories", "ingredients"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_current_weekly_plan",
            "description": "Lekéri az aktuális heti menütervet, extra tételeket és az Általános/Háztartási listát.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_full_weekly_plan",
            "description": "Elmenti a teljes heti (hetfo..vasarnap, reggeli/ebed/vacsora) menütervet és a +1 ajánlás megjegyzését.",
            "parameters": {
                "type": "object",
                "properties": {
                    "recommendation_note": {
                        "type": "string",
                        "description": "Rövid indoklás, mi a heti +1 új receptajánlás és miért",
                    },
                    "slots": {
                        "type": "array",
                        "description": "A heti étkezések listája (hetfo, kedd, szerda, csutortok, pentek, szombat, vasarnap x reggeli, ebed, vacsora)",
                        "items": {
                            "type": "object",
                            "properties": {
                                "day": {
                                    "type": "string",
                                    "description": "hetfo | kedd | szerda | csutortok | pentek | szombat | vasarnap",
                                },
                                "meal_type": {
                                    "type": "string",
                                    "description": "reggeli | ebed | vacsora",
                                },
                                "title": {"type": "string"},
                                "recipe_id": {
                                    "type": "integer",
                                    "description": "Ha saját mentett receptből van, annak az ID-ja (különben hagyd ki)",
                                },
                                "pairing_key": {
                                    "type": "string",
                                    "description": "Opcionális köret / pékáru kulcs (pl. vadkovaszos_kenyer, puffasztott_rizs, krumplipure, jazmin_rizs, bulgur, kevert_salata). Ha a receptnek van default_pairing_key-je, de más köret jobban illik (pl. kalóriacél miatt), itt felülbírálhatod!",
                                },
                                "is_recommendation": {
                                    "type": "boolean",
                                    "description": "True pontosan a heti +1 új ajánlásnál",
                                },
                                "custom_ingredients": {
                                    "type": "array",
                                    "description": "Kötelező kitölteni, ha nincs recipe_id (pl. a +1 új ajánlásnál)!",
                                    "items": {
                                        "type": "object",
                                        "properties": {
                                            "name": {"type": "string"},
                                            "quantity": {"type": "number"},
                                            "unit": {"type": "string"},
                                            "is_staple": {"type": "boolean"},
                                        },
                                        "required": ["name", "quantity", "unit"],
                                    },
                                },
                            },
                            "required": ["day", "meal_type", "title"],
                        },
                    },
                },
                "required": ["slots"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_meal_slot",
            "description": "Egyetlen nap egyetlen étkezésének lecserélése (pl. 'kedd ebédre krumplifőzeléket kívántam meg').",
            "parameters": {
                "type": "object",
                "properties": {
                    "day": {
                        "type": "string",
                        "description": "hetfo | kedd | szerda | csutortok | pentek | szombat | vasarnap",
                    },
                    "meal_type": {"type": "string", "description": "reggeli | ebed | vacsora"},
                    "title": {"type": "string", "description": "Az új étel neve"},
                    "recipe_id": {
                        "type": "integer",
                        "description": "Mentett recept ID, ha létezik az adatbázisban",
                    },
                    "pairing_key": {
                        "type": "string",
                        "description": "Opcionális köret / pékáru kulcs (pl. vadkovaszos_kenyer, puffasztott_rizs, krumplipure, jazmin_rizs, bulgur, kevert_salata)",
                    },
                    "custom_ingredients": {
                        "type": "array",
                        "description": "Ha nincs elmentve ez a recept, add meg a hozzávalóit, hogy bekerüljön a bevásárlólistába!",
                        "items": {
                            "type": "object",
                            "properties": {
                                "name": {"type": "string"},
                                "quantity": {"type": "number"},
                                "unit": {"type": "string"},
                                "is_staple": {"type": "boolean"},
                            },
                            "required": ["name", "quantity", "unit"],
                        },
                    },
                },
                "required": ["day", "meal_type", "title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_adhoc_shopping_item",
            "description": "Menet közben eszébe jutott egyszeri tétel hozzáadása az eheti bevásárláshoz (pl. '+2 liter tej').",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "quantity": {"type": "number"},
                    "unit": {"type": "string"},
                    "brand_hint": {"type": "string"},
                },
                "required": ["name", "quantity", "unit"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_general_household_item",
            "description": "Tétel felvétele az Általános / Háztartási (tisztítószer, papírzsepi stb.) egyszeri listára opcionális márkával.",
            "parameters": {
                "type": "object",
                "properties": {
                    "name": {"type": "string", "description": "Pl. papírzsepi, vízkőoldó, mosogatógép kapszula"},
                    "quantity": {"type": "number"},
                    "unit": {"type": "string"},
                    "brand_hint": {"type": "string", "description": "Opcionális pontos márka, pl. Zewa Deluxe vagy Domestos Pine"},
                },
                "required": ["name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_aggregated_shopping_list",
            "description": "Összesíti a heti menü összes hozzávalóját + az adhoc tételeket + az Általános PENDING listát, szétválasztva a kamra-alapanyagokat.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "mark_general_items_placed_in_cart",
            "description": "Átállítja IN_CART státuszra azokat az Általános listás tételeket, amiket SIKERESEN betettél a Kifli kosárba.",
            "parameters": {
                "type": "object",
                "properties": {
                    "items": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "general_item_id": {"type": "integer"},
                                "kifli_product_id": {"type": "string"},
                                "kifli_product_name": {"type": "string"},
                            },
                            "required": ["general_item_id"],
                        },
                    }
                },
                "required": ["items"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "confirm_order_and_clear_general_items",
            "description": "Amikor a felhasználó jelzi, hogy megrendelte a Kifli kosarat: végleg törli/ORDERED-re zárja a kosárba tett Általános tételeket, hogy ne loopoljanak!",
            "parameters": {
                "type": "object",
                "properties": {
                    "include_pending": {
                        "type": "boolean",
                        "description": "True csak akkor, ha kifejezetten az összes általános tétel törlését kérte",
                    }
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember_preferred_kifli_product",
            "description": "Elmenti a felhasználó kedvenc Kifli termékét egy alapanyaghoz (pl. tej -> konkrét Kifli termék ID és név).",
            "parameters": {
                "type": "object",
                "properties": {
                    "ingredient_name": {"type": "string"},
                    "kifli_product_id": {"type": "string"},
                    "kifli_product_name": {"type": "string"},
                },
                "required": ["ingredient_name", "kifli_product_id", "kifli_product_name"],
            },
        },
    },
]


class _AnthropicAssistantMessage:
    """OpenAI-kompatibilis wrapper az Anthropic Messages API válaszához."""

    def __init__(self, content: str, tool_calls: list[Any]) -> None:
        self.role = "assistant"
        self.content = content
        self.tool_calls = tool_calls or None

    def model_dump(self, exclude_none: bool = True) -> dict[str, Any]:
        out: dict[str, Any] = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            out["tool_calls"] = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in self.tool_calls
            ]
        elif not exclude_none:
            out["tool_calls"] = None
        return out


def _convert_messages_to_anthropic(
    messages: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Átalakítja az OpenAI-stílusú üzenetlistát Anthropic Messages API formátumra."""
    system_parts: list[str] = []
    out: list[dict[str, Any]] = []

    def _append_msg(role: str, blocks: list[dict[str, Any]]) -> None:
        if out and out[-1]["role"] == role:
            prev_c = out[-1]["content"]
            if isinstance(prev_c, str):
                prev_blocks = [{"type": "text", "text": prev_c}] if prev_c else []
            else:
                prev_blocks = list(prev_c)
            out[-1]["content"] = prev_blocks + blocks
        else:
            out.append({"role": role, "content": blocks})

    for m in messages:
        role = m.get("role")
        if role == "system":
            txt = str(m.get("content") or "").strip()
            if txt:
                system_parts.append(txt)
        elif role == "user":
            txt = str(m.get("content") or "")
            _append_msg("user", [{"type": "text", "text": txt}])
        elif role == "assistant":
            blocks: list[dict[str, Any]] = []
            txt = str(m.get("content") or "").strip()
            if txt:
                blocks.append({"type": "text", "text": txt})
            for tc in m.get("tool_calls") or []:
                fn = tc.get("function") or {}
                raw_args = fn.get("arguments") or "{}"
                try:
                    parsed_input = json.loads(raw_args) if isinstance(raw_args, str) else dict(raw_args)
                except Exception:
                    parsed_input = {}
                blocks.append(
                    {
                        "type": "tool_use",
                        "id": str(tc.get("id") or "tool_call"),
                        "name": str(fn.get("name") or ""),
                        "input": parsed_input if isinstance(parsed_input, dict) else {},
                    }
                )
            if not blocks:
                blocks.append({"type": "text", "text": ""})
            _append_msg("assistant", blocks)
        elif role == "tool":
            _append_msg(
                "user",
                [
                    {
                        "type": "tool_result",
                        "tool_use_id": str(m.get("tool_call_id") or ""),
                        "content": str(m.get("content") or ""),
                    }
                ],
            )

    return "\n\n".join(system_parts), out


def _convert_tools_to_anthropic(tools: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if not tools:
        return []
    out: list[dict[str, Any]] = []
    for t in tools:
        fn = t.get("function") or {}
        name = fn.get("name")
        if not name:
            continue
        schema = fn.get("parameters") or {"type": "object", "properties": {}}
        if not isinstance(schema, dict) or schema.get("type") != "object":
            schema = {"type": "object", "properties": {}}
        out.append(
            {
                "name": name,
                "description": fn.get("description") or "",
                "input_schema": schema,
            }
        )
    return out


class ChefShoppingAgent:
    def __init__(
        self,
        settings: Settings,
        db: Database,
        kifli: KifliMCPManager,
        secret_key: bytes = b"",
    ) -> None:
        self.settings = settings
        self.db = db
        self.kifli = kifli
        self.secret_key = secret_key

    def resolve_llm_config_for_user(self, user_id: int = 1) -> dict[str, Any]:
        """
        Visszaadja az adott felhasználó aktív AI konfigurációját (BYOK vagy szerver alapértelmezett),
        valamint hogy van-e napi AI hívás-limit (költségvédelem).
        """
        user = self.db.get_user_by_id(user_id)
        is_demo = bool(user and user.get("is_demo"))
        user_key = ""
        if user and user.get("llm_api_key_enc") and self.secret_key:
            user_key = decrypt_secret(self.secret_key, user["llm_api_key_enc"])

        if user and user_key:
            provider = (user.get("llm_provider") or "gemini").strip().lower()
            if provider == "gemini":
                base_url = "https://generativelanguage.googleapis.com/v1beta/openai/"
                model = user.get("llm_model") or "gemini-3.1-flash-lite"
            elif provider == "openai":
                base_url = None
                model = user.get("llm_model") or "gpt-4.1-mini"
            elif provider in ("anthropic", "claude"):
                provider = "anthropic"
                base_url = "https://api.anthropic.com/v1/messages"
                model = user.get("llm_model") or "claude-haiku-4-5-20251001"
            else:
                base_url = user.get("llm_base_url") or "http://localhost:11434/v1"
                model = user.get("llm_model") or "qwen2.5:14b"
            return {
                "provider": provider,
                "base_url": base_url,
                "api_key": user_key,
                "model": model,
                "using_own_key": True,
                "daily_limit": 0,  # saját API kulcsnál nincs limit
                "is_demo": is_demo,
            }

        # Szerver kulcs (alapértelmezett): adminnak korlátlan, demo/vendég usernek napi limit!
        is_admin = bool(user and user.get("is_admin")) or (user is None and user_id == 1)
        daily_limit = 0
        if is_demo:
            daily_limit = self.settings.demo_daily_ai_limit
        elif not is_admin:
            daily_limit = self.settings.server_fallback_daily_ai_limit

        return {
            "provider": self.settings.llm_provider,
            "base_url": self.settings.llm_base_url,
            "api_key": self.settings.llm_api_key,
            "model": self.settings.llm_model,
            "using_own_key": False,
            "daily_limit": daily_limit,
            "is_demo": is_demo,
        }

    def check_and_consume_ai_quota(self, user_id: int = 1) -> dict[str, Any]:
        cfg = self.resolve_llm_config_for_user(user_id)
        limit = int(cfg["daily_limit"])
        used = self.db.get_daily_ai_usage(user_id)
        if limit > 0 and used >= limit:
            raise RuntimeError(
                f"Elérted a napi {limit} db ingyenes AI hívási limitet! "
                "A ⚙️ Beállítások fülön bármikor megadhatod a saját Gemini, OpenAI vagy Claude API kulcsodat a korlátlan használathoz."
            )
        if limit > 0:
            self.db.increment_daily_ai_usage(user_id)
        return cfg

    def _create_client(self, cfg: dict[str, Any] | None = None) -> AsyncOpenAI | None:
        c = cfg or self.resolve_llm_config_for_user(1)
        api_key = c["api_key"]
        if not api_key or "IDE_JON" in api_key:
            raise RuntimeError(
                f"Hiányzik az AI API kulcs ({c['provider']}). Add meg a saját kulcsodat a ⚙️ Beállítások → Saját AI API Kulcs résznél!"
            )
        if c.get("provider") in ("anthropic", "claude"):
            return None
        kwargs: dict[str, Any] = {
            "api_key": api_key,
            "timeout": 40.0,
            "max_retries": 1,
        }
        if c.get("base_url"):
            kwargs["base_url"] = c["base_url"]
        return AsyncOpenAI(**kwargs)

    async def _chat_completion_anthropic(
        self,
        api_key: str,
        model: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.3,
    ) -> Any:
        system_text, anth_messages = _convert_messages_to_anthropic(messages)
        anth_tools = _convert_tools_to_anthropic(tools)

        payload: dict[str, Any] = {
            "model": model,
            "max_tokens": 4096,
            "temperature": temperature,
            "messages": anth_messages,
        }
        if system_text:
            payload["system"] = system_text
        if anth_tools:
            payload["tools"] = anth_tools

        headers = {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }
        async with httpx.AsyncClient(timeout=45.0) as http:
            resp = await http.post(
                "https://api.anthropic.com/v1/messages",
                headers=headers,
                json=payload,
            )
            if resp.status_code >= 400:
                try:
                    err_detail = resp.json().get("error", {}).get("message") or resp.text
                except Exception:
                    err_detail = resp.text
                raise RuntimeError(f"Anthropic API hiba ({resp.status_code}): {err_detail}")
            data = resp.json()

        text_parts: list[str] = []
        tool_calls: list[Any] = []
        for block in data.get("content") or []:
            btype = block.get("type")
            if btype == "text":
                text_parts.append(str(block.get("text") or ""))
            elif btype == "tool_use":
                tool_calls.append(
                    SimpleNamespace(
                        id=str(block.get("id") or "tool_call"),
                        type="function",
                        function=SimpleNamespace(
                            name=str(block.get("name") or ""),
                            arguments=json.dumps(block.get("input") or {}, ensure_ascii=False),
                        ),
                    )
                )

        msg = _AnthropicAssistantMessage(
            content="\n".join(p for p in text_parts if p).strip(),
            tool_calls=tool_calls,
        )
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)])

    async def _chat_completion(
        self,
        client: AsyncOpenAI | None,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        temperature: float = 0.3,
        llm_cfg: dict[str, Any] | None = None,
    ) -> Any:
        c = llm_cfg or {
            "provider": self.settings.llm_provider,
            "model": self.settings.llm_model,
            "api_key": self.settings.llm_api_key,
        }
        provider = (c.get("provider") or "gemini").strip().lower()

        if provider in ("anthropic", "claude"):
            candidates = [c["model"]]
            for fallback_m in ("claude-haiku-4-5-20251001", "claude-sonnet-4-20250514", "claude-3-5-haiku-latest"):
                if fallback_m not in candidates:
                    candidates.append(fallback_m)
            last_err: Exception | None = None
            for mdl in candidates:
                try:
                    return await self._chat_completion_anthropic(
                        api_key=c["api_key"],
                        model=mdl,
                        messages=messages,
                        tools=tools,
                        temperature=temperature,
                    )
                except Exception as exc:
                    last_err = exc
                    log.warning("Anthropic LLM hívás hiba (%s), próba a következővel ha van: %s", mdl, exc)
            assert last_err is not None
            raise last_err

        assert client is not None
        candidates = [c["model"]]
        if provider == "gemini":
            for fallback_m in ("gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-4-hydrogen", "gemini-3.1-flash-lite"):
                if fallback_m not in candidates:
                    candidates.append(fallback_m)

        last_err = None
        for mdl in candidates:
            try:
                call_kwargs: dict[str, Any] = {
                    "model": mdl,
                    "messages": messages,
                    "temperature": temperature,
                }
                if tools:
                    call_kwargs["tools"] = tools
                return await client.chat.completions.create(**call_kwargs)
            except Exception as exc:
                last_err = exc
                log.warning("LLM hívás hiba (%s), próba a következővel ha van: %s", mdl, exc)
        assert last_err is not None
        raise last_err

    async def _build_all_tools(
        self, kifli_client: KifliMCPManager | None = None
    ) -> tuple[list[dict[str, Any]], dict[str, str]]:
        tools = list(LOCAL_TOOLS_SPEC)
        mcp_map: dict[str, str] = {}
        active_kifli = kifli_client
        if active_kifli is None:
            return tools, mcp_map
        try:
            kifli_tools = await active_kifli.list_tools()
            for kt in kifli_tools:
                tools.append(
                    {
                        "type": "function",
                        "function": {
                            "name": kt["llm_name"],
                            "description": kt["description"],
                            "parameters": kt["parameters"],
                        },
                    }
                )
                mcp_map[kt["llm_name"]] = kt["mcp_name"]
        except Exception as exc:
            log.warning("Kifli MCP tool lista nem érhető el (folytatás helyi eszközökkel): %s", exc)
        return tools, mcp_map

    async def _execute_local_tool(
        self, name: str, args: dict[str, Any], user_id: int = 1
    ) -> Any:
        if name == "list_saved_recipes":
            # Token-optimalizálás: az AI menütervezőnek nincs szüksége image_url-re vagy hosszú főzési leírásra
            raw = self.db.list_recipes(category=args.get("category"), user_id=user_id)
            return [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "categories": r["categories"],
                    "servings": r["servings"],
                    "healthy_score": r["healthy_score"],
                    "kcal_per_serving": r["kcal_per_serving"],
                    "protein_g": r["protein_g"],
                    "carbs_g": r["carbs_g"],
                    "fat_g": r["fat_g"],
                    "pairing_mode": r.get("pairing_mode", "none"),
                    "default_pairing_key": r.get("default_pairing_key", ""),
                    "ingredients": [
                        {"name": i["name"], "quantity": i["quantity"], "unit": i["unit"]}
                        for i in r.get("ingredients", [])
                    ],
                }
                for r in raw
            ]

        if name == "list_community_public_recipes":
            raw_comm = self.db.list_community_recipes(
                category=args.get("category"),
                search=args.get("search") or "",
                viewer_user_id=user_id,
                limit=40,
            )
            return [
                {
                    "id": r["id"],
                    "title": r["title"],
                    "author_name": r.get("author_name", ""),
                    "categories": r["categories"],
                    "servings": r["servings"],
                    "healthy_score": r["healthy_score"],
                    "kcal_per_serving": r["kcal_per_serving"],
                    "protein_g": r["protein_g"],
                    "carbs_g": r["carbs_g"],
                    "fat_g": r["fat_g"],
                    "ingredients": [
                        {"name": i["name"], "quantity": i["quantity"], "unit": i["unit"]}
                        for i in r.get("ingredients", [])
                    ],
                }
                for r in raw_comm
            ]

        if name == "save_recipe_to_db":
            return self.db.create_or_update_recipe(
                recipe_id=args.get("recipe_id"),
                title=args["title"],
                categories=args.get("categories", ["ebed"]),
                ingredients=args.get("ingredients", []),
                servings=int(args.get("servings", 2)),
                instructions=args.get("instructions", ""),
                healthy_score=int(args.get("healthy_score", 3) or 3),
                kcal_per_serving=args.get("kcal_per_serving"),
                protein_g=args.get("protein_g"),
                carbs_g=args.get("carbs_g"),
                fat_g=args.get("fat_g"),
                user_id=user_id,
            )

        if name == "get_current_weekly_plan":
            return {
                "weekly_plan": self.db.get_weekly_plan(user_id=user_id),
                "general_items": self.db.list_general_items(include_ordered=False, user_id=user_id),
            }

        if name == "save_full_weekly_plan":
            days_struct: dict[str, dict[str, Any]] = {d[0]: {} for d in DAYS_HU}
            recipes_lookup = {r["id"]: r for r in self.db.list_recipes(user_id=user_id)}
            valid_pkeys = set(self.db.get_pairings_by_key(user_id=user_id).keys())
            for slot in args.get("slots", []):
                dkey = slot["day"].strip().lower()
                mkey = slot["meal_type"].strip().lower()
                if dkey in days_struct:
                    rid = slot.get("recipe_id")
                    pkey = (slot.get("pairing_key") or "").strip()
                    if not pkey and rid and int(rid) in recipes_lookup:
                        rec_ref = recipes_lookup[int(rid)]
                        if rec_ref.get("pairing_mode") in ("bread", "side"):
                            pkey = rec_ref.get("default_pairing_key") or ""
                    slot_data: dict[str, Any] = {
                        "title": slot["title"],
                        "recipe_id": rid,
                        "is_recommendation": bool(slot.get("is_recommendation", False)),
                        "custom_ingredients": slot.get("custom_ingredients") or [],
                    }
                    if pkey and pkey in valid_pkeys:
                        slot_data["pairing_key"] = pkey
                    days_struct[dkey][mkey] = slot_data
            return self.db.save_weekly_plan(
                days=days_struct,
                recommendation_note=args.get("recommendation_note", ""),
                user_id=user_id,
            )

        if name == "update_meal_slot":
            return self.db.update_weekly_meal_slot(
                day_key=args["day"],
                meal_type=args["meal_type"],
                title=args["title"],
                recipe_id=args.get("recipe_id"),
                custom_ingredients=args.get("custom_ingredients"),
                pairing_key=args.get("pairing_key"),
                user_id=user_id,
            )

        if name == "add_adhoc_shopping_item":
            return self.db.add_adhoc_item_to_week(
                name=args["name"],
                quantity=float(args.get("quantity", 1)),
                unit=args.get("unit", "db"),
                brand_hint=args.get("brand_hint", ""),
                user_id=user_id,
            )

        if name == "add_general_household_item":
            return self.db.add_general_item(
                name=args["name"],
                quantity=float(args.get("quantity", 1)),
                unit=args.get("unit", "db"),
                brand_hint=args.get("brand_hint", ""),
                user_id=user_id,
            )

        if name == "get_aggregated_shopping_list":
            return self.db.aggregate_shopping_list(user_id=user_id)

        if name == "mark_general_items_placed_in_cart":
            mapped = [
                {
                    "id": item["general_item_id"],
                    "kifli_product_id": item.get("kifli_product_id", ""),
                    "kifli_product_name": item.get("kifli_product_name", ""),
                }
                for item in args.get("items", [])
            ]
            return self.db.mark_general_items_in_cart(mapped, user_id=user_id)

        if name == "confirm_order_and_clear_general_items":
            return self.db.finalize_order_and_clear_general_items(
                include_pending_if_forced=bool(args.get("include_pending", False)),
                user_id=user_id,
            )

        if name == "remember_preferred_kifli_product":
            return self.db.save_product_preference(
                ingredient_name=args["ingredient_name"],
                kifli_product_id=args["kifli_product_id"],
                kifli_product_name=args["kifli_product_name"],
                user_id=user_id,
            )

        raise ValueError(f"Ismeretlen helyi tool: {name}")

    async def chat(
        self,
        user_message: str,
        source: str = "web",
        user_id: int = 1,
        kifli_client: KifliMCPManager | None = None,
        is_demo: bool = False,
    ) -> str:
        llm_cfg = self.resolve_llm_config_for_user(user_id=user_id)
        if is_demo and not llm_cfg["using_own_key"]:
            self.db.add_chat_message("user", user_message, source=source, user_id=user_id)
            demo_reply = (
                "👋 **Demo módban az AI séf csak előnézetben fut (0 API költséggel).**\n\n"
                "Ha saját fiókkal belépsz (Google-fiókkal vagy e-maillel) és a **⚙️ Kamra → Saját AI API Kulcs** "
                "résznél megadod a saját Gemini vagy OpenAI kulcsodat (~30–150 Ft/hó), akkor itt élőben "
                "tudsz velem beszélgetni, heti menüt generálni és 1 kattintással összeállítani a valódi Kifli.hu kosaradat!\n\n"
                "**Addig is próbáld ki bátran az élő, 0 AI-tokenes funkciókat itt a Demóban:**\n"
                "• **🛒 Kosár fül → 🏷️ Spórolás Kifli saját márkákkal** (azonnali csere + kedvenc márkák összehasonlító popup!)\n"
                "• **📅 Menü fül → ✨ Menüválasztó (Egyéni & Páros)** + kattintásos receptcsere\n"
                "• **🧻 Háztartás fül → 🧠 Smart Restock** fogyás-előrejelző"
            )
            self.db.add_chat_message("assistant", demo_reply, source=source, user_id=user_id)
            return demo_reply

        llm_cfg = self.check_and_consume_ai_quota(user_id=user_id)
        client = self._create_client(llm_cfg)
        history = self.db.get_recent_chat_messages(limit=12, user_id=user_id)
        self.db.add_chat_message("user", user_message, source=source, user_id=user_id)

        active_kifli = None if is_demo else (kifli_client or self.kifli)
        kifli_status = (
            await active_kifli.get_status()
            if active_kifli is not None
            else {"authenticated": False}
        )
        if is_demo:
            status_hint = (
                "INTERAKTÍV DEMO SANDBOX MÓD: Menüt, recepteket és háztartási listát teljes értékűen kezelsz, "
                "a Kifli kosár pedig szimulált demó kosár (a felhasználó a Kosár fülön látja és optimalizálhatja)."
            )
        else:
            status_hint = (
                "Kifli.hu MCP kapcsolat: AKTÍV (tudsz keresni és kosarat építeni)."
                if kifli_status["authenticated"]
                else "Kifli.hu MCP kapcsolat: NINCS BEJELENTKEZVE (menüt és listát tudsz tervezni, de a kosárba rakáshoz kérd meg a felhasználót, hogy lépjen be a Kifli MCP fülön)."
            )

        ps = self.db.get_planner_settings(user_id=user_id)
        household_size = int(ps.get("household_size", 2) or 2)
        plan_days_cnt = max(1, min(7, int(ps.get("plan_days", 7) or 7)))
        days_per_meal = max(1, min(4, int(ps.get("days_per_meal", 2) or 2)))
        active_day_labels = ", ".join(d[1] for d in DAYS_HU[:plan_days_cnt])
        repeat_rule = (
            "minden napra KÜLÖNBÖZŐ főételt tervezz (1 kaja = 1 nap)!"
            if days_per_meal == 1
            else f"1 főtt ételt (ebéd) **{days_per_meal} egymást követő napra** ismételj meg (pl. {days_per_meal} napos blokkokban)!"
        )
        pref_lines = [
            "AKTÍV FELHASZNÁLÓI PREFERENCIÁK (KÖTELEZŐ BETARTANI!):",
            f"- HÁZTARTÁS MÉRETE: **{household_size} főre** tervezz és számolj adagokat!",
            f"- TERVEZETT NAPOK SZÁMA: **{plan_days_cnt} napra** tervezz ({active_day_labels}) — a többi napot hagyd üresen!",
            f"- FŐZÉSI RITMUS (1 kaja hány napig): {repeat_rule}",
        ]
        if ps.get("weekly_budget_ft", 0) > 0:
            pref_lines.append(
                f"- HETI BÜDZSÉ KORLÁT: max. {ps['weekly_budget_ft']} Ft! "
                "Menütervezésnél kerüld a drága alapanyagok (pl. lazac, marha, drága sajtok) halmozását, "
                "kosárépítésnél pedig válaszd a kedvezőbb árú/akciós kiszereléseket, hogy beférjünk a keretbe! "
                "Ha a végösszeg mégis túllépi, röviden emeld ki a 2-3 legdrágább tételt."
            )
        daily_cal = int(ps.get("daily_calorie_target", 0) or 0)
        if daily_cal > 0:
            cal_min = round(daily_cal * 0.90)
            cal_max = round(daily_cal * 1.10)
            pref_lines.append(
                f"- NAPI KALÓRIACÉL: **{daily_cal} kcal / fő / nap** (MAX ±10% eltérés, azaz **{cal_min}–{cal_max} kcal/nap**)! "
                "A receptek `kcal_per_serving` értékeit add össze naponta (reggeli + ebéd + vacsora), "
                "és úgy párosítsd az ételeket minden egyes napra, hogy a napi összkalória 1 főre számolva szigorúan ebben a ±10%-os tartományban maradjon!"
            )
        if ps.get("allergens"):
            allerg_set = {a.lower() for a in ps["allergens"]}
            diet_rules: list[str] = []
            if "laktóz" in allerg_set:
                diet_rules.append(
                    "LAKTÓZMENTES DIÉTA: Minden tejtermékből (tej, tejföl, sajt, vaj, tejszín, joghurt, túró stb.) "
                    "KÖTELEZŐEN **laktózmentes** (vagy növényi) terméket keress és tegyél a kosárba (pl. 'laktózmentes tej', 'laktózmentes tejföl')! "
                    "SOHA NE hagyd ki a tejet/tejterméket emiatt a kosárból, és SOHA NE tegyél be sima laktózos tejfölt/tejet/sajtot!"
                )
            if "glutén" in allerg_set:
                diet_rules.append(
                    "GLUTÉNMENTES DIÉTA: Tészta, kenyér, liszt, nokedli esetén KÖTELEZŐEN **gluténmentes** változatot keress és tegyél a kosárba, ne hagyd ki őket!"
                )
            strict_ban = [a for a in ps["allergens"] if a.lower() not in ("laktóz", "glutén")]
            if strict_ban:
                diet_rules.append(
                    f"TILTOTT ALLERGÉNEK: {', '.join(strict_ban)} — ezeket tartalmazó receptet és terméket TILOS választani (ellenőrizd `kifli__get_products_composition_batch`-csel ha bizonytalan)!"
                )
            pref_lines.append("- " + " ".join(diet_rules))
        if ps.get("prefer_private_label"):
            pref_lines.append(
                "- KIFLI SAJÁTMÁRKA ELŐNYBEN: Ha a felhasználó nem adott meg konkrét kedvenc márkát, részesítsd előnyben a kiváló ár-érték arányú Kifli saját márkákat: **Miil** (tejtermék), **Moddia** (papíráru), **Yutto** (magvak/gabona), **Ubomi** (kávé/ital), **Dacello** (felvágott/hús), **Kitchin** (alapanyag/tészta/konzerv), **Pappudia** (készétel)!"
            )
        if ps.get("prefer_discounts_and_save_food"):
            pref_lines.append(
                "- AKCIÓK & 'MENTSD MEG AZ ÉTELT' FÓKUSZ: Heti menütervezésnél és kosárépítésnél nézd meg a `kifli__get_discounted_items` kínálatot is, és részesítsd előnyben az akciós / Mentsd meg az ételt termékeket!"
            )
        pref_lines.append(
            f"- CÉL HETI ÁTLAG HEALTHY SCORE: legalább {ps.get('min_healthy_score', 3.4)} / 5.0!"
        )
        if ps.get("ai_recommendations_enabled", True):
            rec_count = int(ps.get("ai_recommendation_count", 1) or 1)
            rec_meals = ps.get("ai_recommendation_meals") or ["ebed"]
            pref_lines.append(
                f"- AI ÚJ RECEPTAJÁNLÁS: BEKAPCSOLVA! Pontosan **{rec_count} db** új, még nem mentett receptajánlást tegyél a heti menübe (`is_recommendation: true`), KIZÁRÓLAG ezekben a kategóriákban: **{', '.join(rec_meals)}**!"
            )
        else:
            pref_lines.append(
                "- AI ÚJ RECEPTAJÁNLÁS: KIKAPCSOLVA! NE találj ki új/random receptet, KIZÁRÓLAG az engedélyezett receptforrásokból állítsd össze a teljes heti menüt (`is_recommendation: false` mindenhol)!"
            )

        recipe_sources = ps.get("recipe_sources") or ["own"]
        source_parts: list[str] = []
        if "own" in recipe_sources:
            source_parts.append("SAJÁT mentett receptek (`list_saved_recipes`)")
        if "community" in recipe_sources:
            source_parts.append("KÖZÖSSÉGI nyilvános receptek (`list_community_public_recipes`)")
        if "kifli" in recipe_sources:
            source_parts.append("KIFLI.HU receptek (`kifli__search_recipes_by_vector_similarity` / `kifli__get_recipe_detail`)")
        pref_lines.append(
            f"- ENGEDÉLYEZETT RECEPTFORRÁSOK MENÜTERVEZÉSHEZ: **{', '.join(source_parts)}**. "
            "Kizárólag a felsorolt forrásokból válogass!"
        )
        prefs_block = "\n".join(pref_lines)

        messages: list[dict[str, Any]] = [
            {"role": "system", "content": f"{SYSTEM_PROMPT_HU}\n\n[{status_hint}]\n\n{prefs_block}"},
        ]
        for h in history:
            if h["role"] in ("user", "assistant"):
                messages.append({"role": h["role"], "content": h["content"]})
        messages.append({"role": "user", "content": user_message})

        tools, mcp_map = await self._build_all_tools(active_kifli)

        for _step in range(24):
            resp = await self._chat_completion(
                client=client,
                messages=messages,
                tools=tools,
                temperature=0.3,
                llm_cfg=llm_cfg,
            )
            choice = resp.choices[0].message
            tool_calls = choice.tool_calls or []

            if not tool_calls:
                reply_text = (choice.content or "").strip() or "Kész!"
                self.db.add_chat_message("assistant", reply_text, source=source, user_id=user_id)
                return reply_text

            assistant_dump = choice.model_dump(exclude_none=True)
            assistant_dump.setdefault("content", "")
            messages.append(assistant_dump)

            for tc in tool_calls:
                fn_name = tc.function.name
                try:
                    parsed_args = json.loads(tc.function.arguments or "{}")
                except json.JSONDecodeError:
                    parsed_args = {}

                try:
                    if fn_name in mcp_map and active_kifli is not None:
                        raw_out = await active_kifli.call_tool(mcp_map[fn_name], parsed_args)
                        tool_output = raw_out
                    else:
                        res = await self._execute_local_tool(fn_name, parsed_args, user_id=user_id)
                        tool_output = json.dumps(res, ensure_ascii=False)
                except Exception as exc:
                    log.exception("Hiba a(z) %s tool futtatásakor", fn_name)
                    tool_output = json.dumps({"error": str(exc)}, ensure_ascii=False)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "content": tool_output,
                    }
                )

        fallback = "Elértem a maximális eszközlépés-számot, kérlek ellenőrizd a kosarat vagy pontosíts!"
        self.db.add_chat_message("assistant", fallback, source=source, user_id=user_id)
        return fallback

    async def generate_monday_weekly_proposal(
        self,
        user_id: int = 1,
        kifli_client: KifliMCPManager | None = None,
        is_demo: bool = False,
        mode: str = "reset_all",
    ) -> str:
        clean_mode = "fill_empty" if str(mode).strip().lower() == "fill_empty" else "reset_all"
        ps = self.db.get_planner_settings(user_id=user_id)
        if ps.get("ai_recommendations_enabled", True):
            rec_count = int(ps.get("ai_recommendation_count", 1) or 1)
            rec_meals = ", ".join(ps.get("ai_recommendation_meals") or ["ebed"])
            reco_instruction = (
                f"+ pontosan **{rec_count} db** izgalmas ÚJ receptajánlással "
                f"(`is_recommendation=true`, kizárólag `{rec_meals}` kategóriá(k)ban, "
                "kitöltött `custom_ingredients`-szel, aminek minden hozzávalója kapható a Kiflin)"
            )
            reco_summary = f"emeld ki a 🌟 +{rec_count} új ajánlást ({rec_meals}), "
        else:
            reco_instruction = (
                "KIZÁRÓLAG a saját mentett receptekből (NE tegyél bele új/random AI ötletet, mert ki van kapcsolva!)"
            )
            reco_summary = ""

        household_size = int(ps.get("household_size", 2) or 2)
        plan_days_cnt = max(1, min(7, int(ps.get("plan_days", 7) or 7)))
        days_per_meal = max(1, min(4, int(ps.get("days_per_meal", 2) or 2)))
        active_day_labels = ", ".join(d[1] for d in DAYS_HU[:plan_days_cnt])
        recipe_sources = ps.get("recipe_sources") or ["own"]
        src_steps: list[str] = []
        if "own" in recipe_sources:
            src_steps.append("a saját mentett receptjeinket (`list_saved_recipes`)")
        if "community" in recipe_sources:
            src_steps.append("a közösségi nyilvános recepteket (`list_community_public_recipes`)")
        if "kifli" in recipe_sources:
            src_steps.append("a Kifli.hu recepteket (`kifli__search_recipes_by_vector_similarity`)")
        src_text = ", ".join(src_steps) or "a saját mentett receptjeinket (`list_saved_recipes`)"

        daily_cal = int(ps.get("daily_calorie_target", 0) or 0)
        cal_rule = ""
        if daily_cal > 0:
            cal_rule = (
                f" Minden egyes nap (reggeli + ebéd + vacsora) 1 főre számolt összkalóriája "
                f"legyen **{daily_cal} kcal ±10%** (azaz **{round(daily_cal * 0.90)}–{round(daily_cal * 1.10)} kcal/nap**) között!"
            )

        mode_instruction = ""
        if clean_mode == "reset_all":
            if not is_demo:
                self.db.reset_weekly_plan(user_id=user_id)
            mode_instruction = (
                "TELJES ÚJRATERVEZÉS MÓD: A heti menüt előzetesen töröltük, tehát TISZTA LAPPAL tervezz meg "
                "minden egyes aktív napot (reggeli, ebéd, vacsora) frissen!"
            )
        else:
            existing_plan = self.db.get_weekly_plan(user_id=user_id) or {}
            existing_days = existing_plan.get("days") or {}
            kept_lines: list[str] = []
            for d_code, d_label in DAYS_HU[:plan_days_cnt]:
                d_slots = existing_days.get(d_code) or {}
                for mc in ("reggeli", "ebed", "vacsora"):
                    sl = d_slots.get(mc)
                    if sl and sl.get("title"):
                        rid_txt = f" (recipe_id={sl['recipe_id']})" if sl.get("recipe_id") else ""
                        kept_lines.append(f"- {d_code}.{mc}: {sl['title']}{rid_txt}")
            if kept_lines:
                mode_instruction = (
                    "CSAK AZ ÜRES HELYEK FELTÖLTÉSE MÓD: Az alábbi már kiválasztott ételeket KÖTELEZŐEN TARTSD MEG "
                    "változatlanul a `save_full_weekly_plan` hívásban, és KIZÁRÓLAG a még üres napokat/étkezéseket töltsd ki:\n"
                    + "\n".join(kept_lines)
                )
            else:
                mode_instruction = "A heti menü jelenleg üres, töltsd ki az összes aktív napot!"

        prompt = (
            f"Készíts nekünk egy friss menütervezetet **{household_size} főre**, pontosan **{plan_days_cnt} napra** ({active_day_labels}: reggeli, ebéd, vacsora), "
            f"úgy hogy 1 főtt étel **{days_per_meal} napig** legyen!{cal_rule}\n"
            f"{mode_instruction}\n"
            f"1) Nézd meg az engedélyezett receptforrásokat: {src_text} (figyelve a `healthy_score` értékekre!) és az Általános/Háztartási listánkat (`get_current_weekly_plan`). "
            "2) Ha a Kifli MCP be van jelentkezve, KÖTELEZŐEN ellenőrizd a `kifli__batch_search_products` eszközzel a kiszemelt receptek fő/szezonális alapanyagait (pl. kelkáposzta, friss hal, speciális zöldség): ha egy fő hozzávaló NINCS készleten a Kiflin, NE ajánld fel azt az ételt erre a hétre! "
            f"3) Állítsd össze a heti menüt kiegyensúlyozott `healthy_score` elosztással (heti átlag >= {ps.get('min_healthy_score', 3.4)}) {reco_instruction}, és mentsd el a `save_full_weekly_plan` eszközzel! "
            f"4) Köszönj nekünk, mutasd be áttekinthetően a heti menüt (röviden jelezve a heti átlag healthy score-t és ha valamit készlethiány miatt ki kellett hagyni), {reco_summary}sorold fel mi van az 🧻 Általános listán, és kérdezd meg: 'Mit szólsz hozzá? Módosítsunk valamin, vagy összerakhatom a Kifli kosarat?'"
        )
        return await self.chat(
            prompt,
            source="scheduler",
            user_id=user_id,
            kifli_client=kifli_client,
            is_demo=is_demo,
        )

    async def build_kifli_cart_fast(
        self,
        user_id: int = 1,
        kifli_client: KifliMCPManager | None = None,
    ) -> dict[str, Any]:
        """
        Villámgyors, 100%-os lefedettségű hibrid Kifli.hu kosárépítő:
        1) Python: lekéri a teljes összesített bevásárlólistát + általános PENDING tételeket (0 AI token)
        2) Python + asyncio.gather: párhuzamosan megkeresi az ÖSSZES tételt a Kiflin 4-esével (~2 mp)
        3) 1-körös AI JSON döntés: kiválasztja minden tételhez a legjobb terméket + pontos csomagszámot
           (Python fallbackkel, így egyetlen tétel sem maradhat ki!)
        4) Python: EGYETLEN add_items_to_cart hívással beteszi mindet + frissíti az anti-loop IN_CART státuszt.
        """
        active_kifli = kifli_client or self.kifli
        kifli_status = await active_kifli.get_status()
        if not kifli_status.get("authenticated"):
            raise RuntimeError(
                "A Kifli.hu fiókod nincs összekapcsolva. Lépj be először a ⚙️ Beállítások fülön!"
            )

        agg = self.db.aggregate_shopping_list(user_id=user_id)
        ps = self.db.get_planner_settings(user_id=user_id)

        # Összes megvásárolandó tétel egy listában
        work_items: list[dict[str, Any]] = []
        for it in agg.get("recipe_and_adhoc_items", []):
            work_items.append(
                {
                    "kind": "recipe",
                    "name": it["name"],
                    "quantity": it["quantity"],
                    "unit": it["unit"],
                    "search_hint": it.get("search_hint") or it["name"],
                    "brand_hint": it.get("brand_hint") or "",
                    "diet_tags": it.get("diet_tags") or [],
                    "preferred": it.get("preferred_kifli_product"),
                    "used_in": it.get("used_in") or [],
                }
            )
        for g in agg.get("general_pending_items", []):
            hint = f"{g.get('brand_hint', '')} {g['name']}".strip() if g.get("brand_hint") else g["name"]
            work_items.append(
                {
                    "kind": "general",
                    "general_item_id": int(g["general_item_id"]),
                    "name": g["name"],
                    "quantity": g["quantity"],
                    "unit": g["unit"],
                    "search_hint": hint,
                    "brand_hint": g.get("brand_hint") or "",
                    "diet_tags": [],
                    "preferred": g.get("preferred_kifli_product"),
                    "used_in": ["Háztartási lista"],
                }
            )

        if not work_items:
            msg = "A heti menüd és a háztartási listád is üres, így nincs mit a Kifli kosárba tenni."
            self.db.add_chat_message("assistant", msg, source="web", user_id=user_id)
            return {"added_count": 0, "missing_items": [], "summary": msg}

        # 2) Párhuzamos Kifli MCP keresés (max 4 query / hívás, egyszerre futnak!)
        def _build_query_kw(wi: dict[str, Any]) -> str:
            if wi.get("preferred") and wi["preferred"].get("name"):
                return str(wi["preferred"]["name"])[:60]
            base = str(wi.get("search_hint") or wi["name"]).strip()
            brand = str(wi.get("brand_hint") or "").strip()
            if brand and brand.lower() not in base.lower():
                return f"{brand} {base}"[:60]
            return base[:60]

        indexed = list(enumerate(work_items))
        chunks = [indexed[i : i + 4] for i in range(0, len(indexed), 4)]

        async def _search_chunk(chunk: list[tuple[int, dict[str, Any]]]) -> list[tuple[int, list[dict[str, Any]]]]:
            queries = [{"keyword": _build_query_kw(wi)} for _, wi in chunk]
            try:
                raw = await active_kifli.call_tool_untruncated(
                    "batch_search_products",
                    {
                        "queries": queries,
                        "context": "Search Kifli.hu products for weekly shopping list",
                    },
                )
                data = json.loads(raw)
                results = data.get("results") or []
                out: list[tuple[int, list[dict[str, Any]]]] = []
                for pos, (orig_idx, _wi) in enumerate(chunk):
                    res = results[pos] if pos < len(results) else {}
                    prods = res.get("products") or []
                    in_stock = [p for p in prods if p.get("inStock", True)][:5]
                    compact = [
                        {
                            "id": int(p.get("productId") or p.get("id") or 0),
                            "name": str(p.get("productName") or p.get("name") or ""),
                            "brand": str(p.get("brand") or ""),
                            "amount": str(p.get("textualAmount") or p.get("unit") or ""),
                            "price_ft": p.get("price") or p.get("fullPrice") or 0,
                        }
                        for p in in_stock
                        if int(p.get("productId") or p.get("id") or 0) > 0
                    ]
                    out.append((orig_idx, compact))
                return out
            except Exception as exc:
                log.warning("Fast cart batch_search hiba: %s", exc)
                return [(orig_idx, []) for orig_idx, _ in chunk]

        chunk_results = await asyncio.gather(*(_search_chunk(ch) for ch in chunks))
        candidates_by_idx: dict[int, list[dict[str, Any]]] = {}
        for batch in chunk_results:
            for orig_idx, prods in batch:
                candidates_by_idx[orig_idx] = prods

        # 3) 1-körös AI JSON döntés (nincs 24-lépéses tool loop -> ~2-3 mp!)
        ai_items_payload: list[dict[str, Any]] = []
        for idx, wi in enumerate(work_items):
            cands = candidates_by_idx.get(idx) or []
            if wi.get("preferred") and wi["preferred"].get("id"):
                pref_id = int(wi["preferred"]["id"])
                if not any(c["id"] == pref_id for c in cands):
                    cands = [
                        {
                            "id": pref_id,
                            "name": f"⭐ KEDVENC: {wi['preferred']['name']}",
                            "brand": "",
                            "amount": "",
                            "price_ft": 0,
                        }
                    ] + cands
            candidates_by_idx[idx] = cands
            if cands:
                ai_items_payload.append(
                    {
                        "idx": idx,
                        "needed": f"{wi['quantity']} {wi['unit']} {wi['name']}",
                        "diet_tags": wi["diet_tags"],
                        "brand_hint": wi["brand_hint"],
                        "candidates": cands,
                    }
                )

        picks_by_idx: dict[int, tuple[int, int, str]] = {}
        if ai_items_payload:
            try:
                llm_cfg = self.check_and_consume_ai_quota(user_id=user_id)
                client = self._create_client(llm_cfg)
                pref_notes = [
                    f"Háztartás: {ps.get('household_size', 2)} fő.",
                    f"Sajátmárka (Miil, Moddia, Yutto, Kitchin, Dacello, Ubomi) előnyben: {'IGEN' if ps.get('prefer_private_label', True) else 'NEM'}.",
                    f"Allergének: {', '.join(ps.get('allergens') or []) or 'nincs'}.",
                    f"Heti büdzsé: {ps.get('weekly_budget_ft', 0)} Ft (0=nincs limit).",
                ]
                sys_prompt = (
                    "Te egy pontos Kifli.hu bevásárló-asszisztens vagy. "
                    "MINDEN egyes megadott `idx` tételhez válaszd ki a legjobb raktáron lévő terméket a `candidates` listából "
                    "és számold ki a pontos CSOMAG/DARAB számot (`quantity`, egész szám >= 1)!\n"
                    "SZABÁLYOK:\n"
                    "1. `quantity` MINDIG csomag/darabszám (pl. 500 g kell és 500 g-os a csomag -> quantity=1; 1.4 kg kenyér és 750 g-os vekni -> quantity=2; 12 db tojás és 10 db-os doboz -> quantity=2; SOHA nem gramm!).\n"
                    "2. Ha `diet_tags` tartalmazza a `laktózmentes` vagy `gluténmentes` címkét, SZIGORÚAN csak mentes terméket válassz!\n"
                    "3. Ha `⭐ KEDVENC` jelölt van (és nem ütközik allergénnel), azt válaszd!\n"
                    "4. Ha `brand_hint` meg van adva, azt a márkát részesítsd előnyben.\n"
                    "5. Válaszolj KIZÁRÓLAG érvényes JSON objektummal: "
                    '{"picks": [{"idx": 0, "product_id": 12345, "quantity": 1}]}\n'
                    "MINDEN `idx`-nek szerepelnie kell a `picks` tömbben!"
                )
                resp = await self._chat_completion(
                    client=client,
                    messages=[
                        {"role": "system", "content": sys_prompt},
                        {
                            "role": "user",
                            "content": "\n".join(pref_notes)
                            + "\n\nTételek és Kifli jelöltek:\n"
                            + json.dumps(ai_items_payload, ensure_ascii=False),
                        },
                    ],
                    tools=None,
                    temperature=0.1,
                    llm_cfg=llm_cfg,
                )
                raw_txt = (resp.choices[0].message.content or "{}").strip()
                if raw_txt.startswith("```"):
                    raw_txt = raw_txt.strip("`").lstrip("json").strip()
                parsed = json.loads(raw_txt)
                for p in parsed.get("picks") or []:
                    try:
                        p_idx = int(p["idx"])
                        p_pid = int(p["product_id"])
                        p_qty = max(1, min(10, int(round(float(p.get("quantity", 1))))))
                        cands = candidates_by_idx.get(p_idx) or []
                        matched_c = next((c for c in cands if c["id"] == p_pid), None)
                        if matched_c:
                            picks_by_idx[p_idx] = (p_pid, p_qty, matched_c["name"])
                    except Exception:
                        continue
            except Exception as exc:
                log.warning("Fast cart AI kiválasztás hiba (Python fallback aktiválva): %s", exc)

        # Garantált 100%-os lefedettség: ha az AI bármelyik tételt kihagyta, az 1. raktáron lévő jelölt megy be!
        missing_items: list[str] = []
        cart_add_merged: dict[int, int] = {}
        added_descriptions: list[str] = []
        general_placed: list[dict[str, Any]] = []

        for idx, wi in enumerate(work_items):
            cands = candidates_by_idx.get(idx) or []
            if not cands:
                missing_items.append(f"{wi['name']} ({wi['quantity']} {wi['unit']})")
                continue
            if idx in picks_by_idx:
                pid, qty, pname = picks_by_idx[idx]
            else:
                pid = int(cands[0]["id"])
                qty = 1
                pname = str(cands[0]["name"])
            cart_add_merged[pid] = cart_add_merged.get(pid, 0) + qty
            added_descriptions.append(f"• **{pname}** × {qty} ({wi['name']} — {wi['quantity']} {wi['unit']})")
            if wi["kind"] == "general":
                general_placed.append(
                    {
                        "id": wi["general_item_id"],
                        "kifli_product_id": str(pid),
                        "kifli_product_name": pname,
                    }
                )

        # 4) EGYETLEN add_items_to_cart hívás a Kifli.hu kosárba!
        if cart_add_merged:
            items_payload = [
                {"productId": pid, "quantity": qty} for pid, qty in cart_add_merged.items()
            ]
            await active_kifli.call_tool_untruncated(
                "add_items_to_cart",
                {
                    "items": items_payload,
                    "context": "Add all weekly meal plan and household items to Kifli.hu cart",
                },
            )

        if general_placed:
            self.db.mark_general_items_in_cart(general_placed, user_id=user_id)

        # Összefoglaló a chatbe
        lines = [
            f"🥐 **Elkészült a Kifli.hu kosarad ({len(added_descriptions)}/{len(work_items)} tétel bekerült)!**",
            "",
            *added_descriptions,
        ]
        if missing_items:
            lines.append("")
            lines.append("⚠️ **Nem volt készleten / nem találtam a Kiflin:** " + ", ".join(missing_items))
        staples = agg.get("staples_assumed_at_home") or []
        if staples:
            lines.append("")
            lines.append(f"🧂 *Kamrából kihagyva (ugye van otthon?):* {', '.join(staples)}")

        summary_text = "\n".join(lines)
        self.db.add_chat_message("assistant", summary_text, source="web", user_id=user_id)
        return {
            "added_count": len(added_descriptions),
            "total_items": len(work_items),
            "missing_items": missing_items,
            "summary": summary_text,
        }

    async def optimize_cart_with_private_label(
        self, user_id: int = 1, kifli_client: KifliMCPManager | None = None
    ) -> str:
        prompt = (
            "Nézd át a jelenlegi élő Kifli.hu kosaramat (`kifli__get_cart`), és keress olcsóbb, "
            "jó minőségű **Kifli saját márkás** alternatívákat (Miil, Moddia, Yutto, Ubomi, Dacello, Kitchin, Pappudia) "
            "vagy épp akciós helyettesítőket a drágább márkás termékek helyett (figyelve az aktív allergén szűrőkre és kedvenc márkákra)! "
            "Cseréld le a kosárban azokat a tételeket, ahol érdemi (min. 10%) megtakarítás érhető el, "
            "majd írd meg tételesen mit mire cseréltél, és pontosan hány Ft-ot spóroltunk vele!"
        )
        return await self.chat(prompt, source="web", user_id=user_id, kifli_client=kifli_client)

    async def parse_recipe_from_text_or_url(
        self, text_or_url: str, user_id: int = 1
    ) -> dict[str, Any]:
        """URL vagy bemásolt szöveg alapján strukturált receptet nyer ki és elmenti."""
        user = self.db.get_user_by_id(user_id)
        llm_cfg = self.resolve_llm_config_for_user(user_id=user_id)
        if user and user.get("is_demo") and not llm_cfg["using_own_key"]:
            raise RuntimeError(
                "Demo módban az AI recept-import ki van kapcsolva. Saját fiókban (saját Gemini/OpenAI API kulccsal vagy Claude MCP-vel) teljes értékűen működik!"
            )
        llm_cfg = self.check_and_consume_ai_quota(user_id=user_id)
        raw_content = text_or_url.strip()
        source_url = ""
        if raw_content.startswith(("http://", "https://")) and "\n" not in raw_content:
            source_url = raw_content
            async with httpx.AsyncClient(timeout=15.0, follow_redirects=True) as http:
                r = await http.get(source_url, headers={"User-Agent": "Mozilla/5.0"})
                r.raise_for_status()
                raw_content = r.text[:25000]

        client = self._create_client(llm_cfg)
        extract_prompt = (
            "Nyerj ki az alábbi szövegből/HTML-ből egyetlen receptet szigorúan JSON formátumban, "
            "és becsüld meg az 1 adagra jutó kalóriát és makrókat (kcal_per_serving, protein_g, carbs_g, fat_g) is!\n"
            "Sémanév-kulcsok:\n"
            '{"title": "...", "categories": ["reggeli"|"ebed"|"vacsora"], "servings": 2, "healthy_score": 3, '
            '"kcal_per_serving": 520, "protein_g": 32.0, "carbs_g": 48.0, "fat_g": 20.0, '
            '"instructions": "rövid magyar összefoglaló", '
            '"ingredients": [{"name": "...", "quantity": 1.0, "unit": "g|dkg|kg|ml|dl|l|db|ek|tk|csipet", "is_staple": false}]}\n\n'
            f"Forrás:\n{raw_content}"
        )
        resp = await self._chat_completion(
            client=client,
            messages=[
                {"role": "system", "content": "Csak érvényes JSON objektummal válaszolj, markdown keret nélkül."},
                {"role": "user", "content": extract_prompt},
            ],
            temperature=0.1,
            llm_cfg=llm_cfg,
        )
        txt = (resp.choices[0].message.content or "{}").strip()
        if txt.startswith("```"):
            txt = txt.strip("`")
            if txt.startswith("json"):
                txt = txt[4:].strip()
        parsed = json.loads(txt)
        return self.db.create_or_update_recipe(
            title=parsed.get("title", "Importált recept"),
            categories=parsed.get("categories", ["ebed"]),
            servings=int(parsed.get("servings", 2)),
            healthy_score=int(parsed.get("healthy_score", 3) or 3),
            kcal_per_serving=int(parsed.get("kcal_per_serving", 0) or 0),
            protein_g=float(parsed.get("protein_g", 0) or 0),
            carbs_g=float(parsed.get("carbs_g", 0) or 0),
            fat_g=float(parsed.get("fat_g", 0) or 0),
            instructions=parsed.get("instructions", ""),
            source_url=source_url,
            ingredients=parsed.get("ingredients", []),
            user_id=user_id,
        )

    async def estimate_recipe_macros(
        self, recipe_id: int, user_id: int = 1
    ) -> dict[str, Any]:
        """1 villám LLM hívással kiszámolja a recept 1 adagra jutó kalóriáját és makróit (P/CH/Zs)."""
        user = self.db.get_user_by_id(user_id)
        llm_cfg = self.resolve_llm_config_for_user(user_id=user_id)
        if user and user.get("is_demo") and not llm_cfg["using_own_key"]:
            raise RuntimeError(
                "Demo módban az AI makró-becslés ki van kapcsolva (kézzel bármikor átírhatod, "
                "saját fiókban saját Gemini/OpenAI API kulccsal 1 kattintásra kiszámolja!)."
            )

        recipes = [r for r in self.db.list_recipes(user_id=user_id) if r["id"] == int(recipe_id)]
        if not recipes:
            raise ValueError(f"Nem található recept ezzel az ID-val: {recipe_id}")
        rec = recipes[0]

        llm_cfg = self.check_and_consume_ai_quota(user_id=user_id)
        client = self._create_client(llm_cfg)
        prompt = (
            "Számold ki reálisan a következő recept **1 adagra jutó** tápértékeit a hozzávalók és az adagszám alapján!\n"
            f"Recept: {rec['title']}\n"
            f"Összes adagszám: {rec['servings']} adag\n"
            f"Hozzávalók (összes adagra): {json.dumps(rec['ingredients'], ensure_ascii=False)}\n\n"
            'Válaszolj SZIGORÚAN egyetlen JSON objektummal: '
            '{"kcal_per_serving": 550, "protein_g": 35.0, "carbs_g": 48.0, "fat_g": 22.0}'
        )
        resp = await self._chat_completion(
            client=client,
            messages=[
                {"role": "system", "content": "Táplálkozástudományi kalkulátor vagy. Csak érvényes JSON-nel válaszolj."},
                {"role": "user", "content": prompt},
            ],
            temperature=0.1,
            llm_cfg=llm_cfg,
        )
        txt = (resp.choices[0].message.content or "{}").strip()
        if txt.startswith("```"):
            txt = txt.strip("`")
            if txt.startswith("json"):
                txt = txt[4:].strip()
        parsed = json.loads(txt)
        return self.db.set_recipe_macros(
            recipe_id=recipe_id,
            kcal_per_serving=int(parsed.get("kcal_per_serving", 0) or 0),
            protein_g=float(parsed.get("protein_g", 0) or 0),
            carbs_g=float(parsed.get("carbs_g", 0) or 0),
            fat_g=float(parsed.get("fat_g", 0) or 0),
            user_id=user_id,
        )
