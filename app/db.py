from __future__ import annotations

import datetime as dt
import json
import secrets
import sqlite3
import unicodedata
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

DAYS_HU = [
    ("hetfo", "Hétfő"),
    ("kedd", "Kedd"),
    ("szerda", "Szerda"),
    ("csutortok", "Csütörtök"),
    ("pentek", "Péntek"),
    ("szombat", "Szombat"),
    ("vasarnap", "Vasárnap"),
]

MEAL_TYPES = ("reggeli", "ebed", "vacsora")
PAIRING_MODES = ("none", "bread", "side")

# ---------------------------------------------------------------------------
# 🥐🍚 Beépített Kísérők (Reggeli pékáruk & Ebéd/Vacsora köretek) — 1 fő / étkezés mennyiségek!
# ---------------------------------------------------------------------------
BUILTIN_PAIRINGS: list[dict[str, Any]] = [
    # --- PÉKÁRU / REGGELI ALAPOK (kind="bread") ---
    {
        "key": "vadkovaszos_kenyer",
        "kind": "bread",
        "title": "Vadkovászos kenyér",
        "emoji": "🍞",
        "kcal_per_serving": 230,
        "protein_g": 7.5,
        "carbs_g": 45.0,
        "fat_g": 1.5,
        "ingredients": [
            {"name": "vadkovászos kenyér", "quantity": 95, "unit": "g", "is_staple": False},
        ],
    },
    {
        "key": "puffasztott_rizs",
        "kind": "bread",
        "title": "Puffasztott rizs",
        "emoji": "🍘",
        "kcal_per_serving": 115,
        "protein_g": 2.4,
        "carbs_g": 24.0,
        "fat_g": 0.8,
        "ingredients": [
            {"name": "puffasztott rizs", "quantity": 30, "unit": "g", "is_staple": False},
        ],
    },
    {
        "key": "tk_tortilla",
        "kind": "bread",
        "title": "Teljes kiőrlésű tortilla",
        "emoji": "🫓",
        "kcal_per_serving": 185,
        "protein_g": 5.5,
        "carbs_g": 31.0,
        "fat_g": 4.0,
        "ingredients": [
            {"name": "teljes kiőrlésű tortilla", "quantity": 1, "unit": "db", "is_staple": False},
        ],
    },
    {
        "key": "csaszarkifli_zsemle",
        "kind": "bread",
        "title": "Friss kifli / zsemle",
        "emoji": "🥐",
        "kcal_per_serving": 260,
        "protein_g": 8.0,
        "carbs_g": 50.0,
        "fat_g": 3.0,
        "ingredients": [
            {"name": "vizes zsemle", "quantity": 2, "unit": "db", "is_staple": False},
        ],
    },
    {
        "key": "teljes_kiorlesu_toast",
        "kind": "bread",
        "title": "Teljes kiőrlésű pirítós",
        "emoji": "🥪",
        "kcal_per_serving": 195,
        "protein_g": 7.5,
        "carbs_g": 34.0,
        "fat_g": 3.0,
        "ingredients": [
            {"name": "teljes kiőrlésű toast kenyér", "quantity": 80, "unit": "g", "is_staple": False},
        ],
    },
    {
        "key": "friss_zoldseg_lowcarb",
        "kind": "bread",
        "title": "Friss zöldségek (kenyér nélkül)",
        "emoji": "🥒",
        "kcal_per_serving": 45,
        "protein_g": 1.8,
        "carbs_g": 8.0,
        "fat_g": 0.4,
        "ingredients": [
            {"name": "koktélparadicsom", "quantity": 80, "unit": "g", "is_staple": False},
            {"name": "kígyóuborka", "quantity": 80, "unit": "g", "is_staple": False},
        ],
    },
    # --- EBÉD / VACSORA KÖRETEK (kind="side") ---
    {
        "key": "krumplipure",
        "kind": "side",
        "title": "Krumplipüré",
        "emoji": "🥔",
        "kcal_per_serving": 255,
        "protein_g": 5.0,
        "carbs_g": 38.0,
        "fat_g": 9.0,
        "ingredients": [
            {"name": "burgonya", "quantity": 250, "unit": "g", "is_staple": False},
            {"name": "tej 2,8%", "quantity": 50, "unit": "ml", "is_staple": False},
            {"name": "vaj", "quantity": 12, "unit": "g", "is_staple": False},
        ],
    },
    {
        "key": "jazmin_rizs",
        "kind": "side",
        "title": "Párolt jázmin rizs",
        "emoji": "🍚",
        "kcal_per_serving": 275,
        "protein_g": 5.5,
        "carbs_g": 61.0,
        "fat_g": 0.6,
        "ingredients": [
            {"name": "jázmin rizs", "quantity": 80, "unit": "g", "is_staple": False},
        ],
    },
    {
        "key": "bulgur",
        "kind": "side",
        "title": "Bulgur",
        "emoji": "🌾",
        "kcal_per_serving": 255,
        "protein_g": 9.0,
        "carbs_g": 52.0,
        "fat_g": 1.0,
        "ingredients": [
            {"name": "bulgur", "quantity": 75, "unit": "g", "is_staple": False},
        ],
    },
    {
        "key": "tepsis_burgonya",
        "kind": "side",
        "title": "Tepsis sült burgonya",
        "emoji": "🍟",
        "kcal_per_serving": 240,
        "protein_g": 4.5,
        "carbs_g": 42.0,
        "fat_g": 6.0,
        "ingredients": [
            {"name": "burgonya", "quantity": 250, "unit": "g", "is_staple": False},
            {"name": "olívaolaj", "quantity": 6, "unit": "ml", "is_staple": True},
        ],
    },
    {
        "key": "edesburgonya",
        "kind": "side",
        "title": "Sült édesburgonya",
        "emoji": "🍠",
        "kcal_per_serving": 225,
        "protein_g": 3.5,
        "carbs_g": 41.0,
        "fat_g": 5.0,
        "ingredients": [
            {"name": "édesburgonya", "quantity": 220, "unit": "g", "is_staple": False},
        ],
    },
    {
        "key": "friss_nokedli",
        "kind": "side",
        "title": "Friss nokedli",
        "emoji": "🥟",
        "kcal_per_serving": 290,
        "protein_g": 9.5,
        "carbs_g": 55.0,
        "fat_g": 3.0,
        "ingredients": [
            {"name": "friss nokedli", "quantity": 180, "unit": "g", "is_staple": False},
        ],
    },
    {
        "key": "kevert_salata",
        "kind": "side",
        "title": "Friss kevert saláta",
        "emoji": "🥗",
        "kcal_per_serving": 95,
        "protein_g": 2.2,
        "carbs_g": 8.0,
        "fat_g": 6.0,
        "ingredients": [
            {"name": "salátakeverék", "quantity": 75, "unit": "g", "is_staple": False},
            {"name": "koktélparadicsom", "quantity": 60, "unit": "g", "is_staple": False},
        ],
    },
    {
        "key": "parolt_zoldseg",
        "kind": "side",
        "title": "Párolt zöldségköret",
        "emoji": "🥦",
        "kcal_per_serving": 105,
        "protein_g": 5.0,
        "carbs_g": 14.0,
        "fat_g": 3.0,
        "ingredients": [
            {"name": "brokkoli", "quantity": 150, "unit": "g", "is_staple": False},
            {"name": "sárgarépa", "quantity": 80, "unit": "g", "is_staple": False},
        ],
    },
]

DEFAULT_STAPLES = [
    "só",
    "fekete bors",
    "étolaj",
    "olívaolaj",
    "finomliszt",
    "kristálycukor",
    "pirospaprika",
    "babérlevél",
    "fokhagyma",
    "ecet",
]

DAIRY_KEYWORDS = (
    "tej",
    "tejföl",
    "tejszín",
    "vaj",
    "túró",
    "sajt",
    "trappista",
    "gouda",
    "joghurt",
    "kefir",
    "mascarpone",
    "mozzarella",
    "krémsajt",
    "cheddar",
    "feta",
    "camembert",
    "parmezán",
    "tejszínhab",
    "ricotta",
)

GLUTEN_KEYWORDS = (
    "tészta",
    "spagetti",
    "penne",
    "fusilli",
    "nokedli",
    "kenyér",
    "zsemle",
    "kifli",
    "liszt",
    "zsemlemorzsa",
    "tortilla",
    "pita",
    "kuszkusz",
    "bulgur",
    "keksz",
)


def normalize_key(text: str) -> str:
    """Kisbetűs, szóköz-normalizált kulcs hozzávaló összevonáshoz és kedvenc márkákhoz."""
    return " ".join(text.strip().lower().split())


def strip_accents(text: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn"
    )


def current_week_monday(today: dt.date | None = None) -> str:
    d = today or dt.date.today()
    monday = d - dt.timedelta(days=d.weekday())
    return monday.isoformat()


def detect_diet_requirements(ingredient_name: str, active_allergens: list[str]) -> list[str]:
    """
    Ha laktóz/glutén szűrő aktív, a tejtermékeket és gluténos tésztákat/kenyereket
    NEM kihagyja, hanem 'laktózmentes' / 'gluténmentes' helyettesítő címkével látja el!
    """
    low = normalize_key(ingredient_name)
    allergs = {a.strip().lower() for a in active_allergens}
    tags: list[str] = []

    if "laktóz" in allergs:
        is_plant_based = any(
            w in low
            for w in ("laktózmentes", "növényi", "zabital", "mandula", "kókusz", "rizsital", "szójaital")
        )
        if not is_plant_based and any(k in low for k in DAIRY_KEYWORDS):
            tags.append("laktózmentes")

    if "glutén" in allergs:
        if "gluténmentes" not in low and any(k in low for k in GLUTEN_KEYWORDS):
            tags.append("gluténmentes")

    return tags


class Database:
    DEFAULT_PLANNER_SETTINGS: dict[str, Any] = {
        "household_size": 2,
        "plan_days": 7,
        "days_per_meal": 2,
        "weekly_budget_ft": 0,
        "daily_calorie_target": 0,
        "allergens": [],
        "prefer_private_label": True,
        "prefer_discounts_and_save_food": True,
        "min_healthy_score": 3.4,
        "ai_recommendations_enabled": True,
        "ai_recommendation_count": 1,
        "ai_recommendation_meals": ["ebed"],
        "recipe_sources": ["own"],
    }

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(str(self.db_path), timeout=15.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _table_columns(self, conn: sqlite3.Connection, table: str) -> set[str]:
        return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    email TEXT NOT NULL UNIQUE,
                    display_name TEXT NOT NULL,
                    password_hash TEXT NOT NULL,
                    is_admin INTEGER NOT NULL DEFAULT 0,
                    is_demo INTEGER NOT NULL DEFAULT 0,
                    llm_provider TEXT NOT NULL DEFAULT '',
                    llm_model TEXT NOT NULL DEFAULT '',
                    llm_base_url TEXT NOT NULL DEFAULT '',
                    llm_api_key_enc TEXT NOT NULL DEFAULT '',
                    mcp_token TEXT NOT NULL DEFAULT '',
                    household_owner_id INTEGER,
                    household_join_code TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS ai_usage_daily (
                    user_id INTEGER NOT NULL,
                    day_iso TEXT NOT NULL,
                    call_count INTEGER NOT NULL DEFAULT 0,
                    PRIMARY KEY (user_id, day_iso)
                );

                CREATE TABLE IF NOT EXISTS recipes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 1,
                    title TEXT NOT NULL,
                    categories_json TEXT NOT NULL,
                    servings INTEGER NOT NULL DEFAULT 2,
                    instructions TEXT NOT NULL DEFAULT '',
                    source_url TEXT NOT NULL DEFAULT '',
                    image_url TEXT NOT NULL DEFAULT '',
                    healthy_score INTEGER NOT NULL DEFAULT 3,
                    kcal_per_serving INTEGER NOT NULL DEFAULT 0,
                    protein_g REAL NOT NULL DEFAULT 0,
                    carbs_g REAL NOT NULL DEFAULT 0,
                    fat_g REAL NOT NULL DEFAULT 0,
                    is_public INTEGER NOT NULL DEFAULT 0,
                    copied_count INTEGER NOT NULL DEFAULT 0,
                    pairing_mode TEXT NOT NULL DEFAULT 'none',
                    default_pairing_key TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS custom_pairings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 1,
                    key TEXT NOT NULL,
                    kind TEXT NOT NULL DEFAULT 'side',
                    title TEXT NOT NULL,
                    emoji TEXT NOT NULL DEFAULT '🍽️',
                    kcal_per_serving INTEGER NOT NULL DEFAULT 0,
                    protein_g REAL NOT NULL DEFAULT 0,
                    carbs_g REAL NOT NULL DEFAULT 0,
                    fat_g REAL NOT NULL DEFAULT 0,
                    ingredients_json TEXT NOT NULL DEFAULT '[]',
                    UNIQUE(user_id, key)
                );

                CREATE TABLE IF NOT EXISTS recipe_ingredients (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
                    name TEXT NOT NULL,
                    quantity REAL NOT NULL DEFAULT 1,
                    unit TEXT NOT NULL DEFAULT 'db',
                    is_staple INTEGER NOT NULL DEFAULT 0,
                    brand_hint TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS general_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 1,
                    name TEXT NOT NULL,
                    quantity REAL NOT NULL DEFAULT 1,
                    unit TEXT NOT NULL DEFAULT 'db',
                    brand_hint TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING', 'IN_CART', 'ORDERED')),
                    kifli_product_id TEXT NOT NULL DEFAULT '',
                    kifli_product_name TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    carted_at TEXT,
                    ordered_at TEXT
                );

                CREATE TABLE IF NOT EXISTS staples (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    key TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    PRIMARY KEY (user_id, key)
                );

                CREATE TABLE IF NOT EXISTS product_preferences (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    ingredient_key TEXT NOT NULL,
                    ingredient_label TEXT NOT NULL,
                    kifli_product_id TEXT NOT NULL,
                    kifli_product_name TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (user_id, ingredient_key)
                );

                CREATE TABLE IF NOT EXISTS weekly_plans (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    week_start TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'IN_CART', 'ORDERED')),
                    plan_json TEXT NOT NULL,
                    adhoc_items_json TEXT NOT NULL DEFAULT '[]',
                    recommendation_note TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (user_id, week_start)
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL DEFAULT 1,
                    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
                    source TEXT NOT NULL DEFAULT 'web',
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS processed_kifli_orders (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    order_id TEXT NOT NULL,
                    processed_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (user_id, order_id)
                );

                CREATE TABLE IF NOT EXISTS planner_settings (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    key TEXT NOT NULL,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (user_id, key)
                );

                CREATE TABLE IF NOT EXISTS tinder_sessions (
                    code TEXT PRIMARY KEY,
                    owner_user_id INTEGER NOT NULL DEFAULT 1,
                    meal_type TEXT NOT NULL DEFAULT 'ebed',
                    target_days_json TEXT NOT NULL DEFAULT '["hetfo","kedd"]',
                    created_at TEXT NOT NULL DEFAULT (datetime('now'))
                );

                CREATE TABLE IF NOT EXISTS tinder_swipes (
                    session_code TEXT NOT NULL REFERENCES tinder_sessions(code) ON DELETE CASCADE,
                    user_slot TEXT NOT NULL CHECK (user_slot IN ('p1', 'p2')),
                    recipe_id INTEGER NOT NULL REFERENCES recipes(id) ON DELETE CASCADE,
                    decision TEXT NOT NULL CHECK (decision IN ('like', 'pass')),
                    swiped_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (session_code, user_slot, recipe_id)
                );
                """
            )

            # Zökkenőmentes migráció régi 1-useres NAS adatbázisról Multi-User sémára (0 adatvesztés!)
            self._migrate_legacy_tables(conn)

            # Alap user_id=1 kezdő adatok, ha teljesen üres a DB
            existing_staples = conn.execute(
                "SELECT COUNT(*) AS c FROM staples WHERE user_id = 1"
            ).fetchone()["c"]
            if existing_staples == 0:
                self._seed_default_staples(conn, user_id=1)

            existing_recipes = conn.execute(
                "SELECT COUNT(*) AS c FROM recipes WHERE user_id = 1"
            ).fetchone()["c"]
            if existing_recipes == 0:
                self._seed_starter_recipes(conn, user_id=1)

    def _migrate_legacy_tables(self, conn: sqlite3.Connection) -> None:
        user_cols = self._table_columns(conn, "users")
        if "household_owner_id" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN household_owner_id INTEGER")
        if "household_join_code" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN household_join_code TEXT NOT NULL DEFAULT ''")

        recipe_cols = self._table_columns(conn, "recipes")
        if "image_url" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN image_url TEXT NOT NULL DEFAULT ''")
        if "healthy_score" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN healthy_score INTEGER NOT NULL DEFAULT 3")
        if "kcal_per_serving" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN kcal_per_serving INTEGER NOT NULL DEFAULT 0")
        if "protein_g" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN protein_g REAL NOT NULL DEFAULT 0")
        if "carbs_g" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN carbs_g REAL NOT NULL DEFAULT 0")
        if "fat_g" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN fat_g REAL NOT NULL DEFAULT 0")
        if "is_public" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN is_public INTEGER NOT NULL DEFAULT 0")
        if "copied_count" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN copied_count INTEGER NOT NULL DEFAULT 0")
        if "pairing_mode" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN pairing_mode TEXT NOT NULL DEFAULT 'none'")
        if "default_pairing_key" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN default_pairing_key TEXT NOT NULL DEFAULT ''")
        if "user_id" not in recipe_cols:
            conn.execute("ALTER TABLE recipes ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1")

        if "user_id" not in self._table_columns(conn, "general_items"):
            conn.execute("ALTER TABLE general_items ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1")

        if "user_id" not in self._table_columns(conn, "chat_messages"):
            conn.execute("ALTER TABLE chat_messages ADD COLUMN user_id INTEGER NOT NULL DEFAULT 1")

        if "owner_user_id" not in self._table_columns(conn, "tinder_sessions"):
            conn.execute(
                "ALTER TABLE tinder_sessions ADD COLUMN owner_user_id INTEGER NOT NULL DEFAULT 1"
            )
        if "accepted_matches_json" not in self._table_columns(conn, "tinder_sessions"):
            conn.execute(
                "ALTER TABLE tinder_sessions ADD COLUMN accepted_matches_json TEXT NOT NULL DEFAULT '[]'"
            )
        if "is_completed" not in self._table_columns(conn, "tinder_sessions"):
            conn.execute(
                "ALTER TABLE tinder_sessions ADD COLUMN is_completed INTEGER NOT NULL DEFAULT 0"
            )

        # Kompozit PK-s táblák átépítése, ha még nincs user_id oszlopuk
        if "user_id" not in self._table_columns(conn, "staples"):
            conn.executescript(
                """
                CREATE TABLE staples_v2 (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    key TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    PRIMARY KEY (user_id, key)
                );
                INSERT OR IGNORE INTO staples_v2 (user_id, key, display_name)
                SELECT 1, key, display_name FROM staples;
                DROP TABLE staples;
                ALTER TABLE staples_v2 RENAME TO staples;
                """
            )

        if "user_id" not in self._table_columns(conn, "product_preferences"):
            conn.executescript(
                """
                CREATE TABLE product_preferences_v2 (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    ingredient_key TEXT NOT NULL,
                    ingredient_label TEXT NOT NULL,
                    kifli_product_id TEXT NOT NULL,
                    kifli_product_name TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (user_id, ingredient_key)
                );
                INSERT OR IGNORE INTO product_preferences_v2
                    (user_id, ingredient_key, ingredient_label, kifli_product_id, kifli_product_name, updated_at)
                SELECT 1, ingredient_key, ingredient_label, kifli_product_id, kifli_product_name, updated_at
                FROM product_preferences;
                DROP TABLE product_preferences;
                ALTER TABLE product_preferences_v2 RENAME TO product_preferences;
                """
            )

        if "user_id" not in self._table_columns(conn, "weekly_plans"):
            conn.executescript(
                """
                CREATE TABLE weekly_plans_v2 (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    week_start TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT', 'IN_CART', 'ORDERED')),
                    plan_json TEXT NOT NULL,
                    adhoc_items_json TEXT NOT NULL DEFAULT '[]',
                    recommendation_note TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (user_id, week_start)
                );
                INSERT OR IGNORE INTO weekly_plans_v2
                    (user_id, week_start, status, plan_json, adhoc_items_json, recommendation_note, updated_at)
                SELECT 1, week_start, status, plan_json, adhoc_items_json, recommendation_note, updated_at
                FROM weekly_plans;
                DROP TABLE weekly_plans;
                ALTER TABLE weekly_plans_v2 RENAME TO weekly_plans;
                """
            )

        if "user_id" not in self._table_columns(conn, "planner_settings"):
            conn.executescript(
                """
                CREATE TABLE planner_settings_v2 (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    key TEXT NOT NULL,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (user_id, key)
                );
                INSERT OR IGNORE INTO planner_settings_v2 (user_id, key, value_json, updated_at)
                SELECT 1, key, value_json, updated_at FROM planner_settings;
                DROP TABLE planner_settings;
                ALTER TABLE planner_settings_v2 RENAME TO planner_settings;
                """
            )

        if "user_id" not in self._table_columns(conn, "processed_kifli_orders"):
            conn.executescript(
                """
                CREATE TABLE processed_kifli_orders_v2 (
                    user_id INTEGER NOT NULL DEFAULT 1,
                    order_id TEXT NOT NULL,
                    processed_at TEXT NOT NULL DEFAULT (datetime('now')),
                    PRIMARY KEY (user_id, order_id)
                );
                INSERT OR IGNORE INTO processed_kifli_orders_v2 (user_id, order_id, processed_at)
                SELECT 1, order_id, processed_at FROM processed_kifli_orders;
                DROP TABLE processed_kifli_orders;
                ALTER TABLE processed_kifli_orders_v2 RENAME TO processed_kifli_orders;
                """
            )

    def _seed_default_staples(self, conn: sqlite3.Connection, user_id: int) -> None:
        for item in DEFAULT_STAPLES:
            conn.execute(
                "INSERT OR IGNORE INTO staples (user_id, key, display_name) VALUES (?, ?, ?)",
                (user_id, normalize_key(item), item),
            )

    def _seed_starter_recipes(self, conn: sqlite3.Connection, user_id: int) -> list[int]:
        starters = [
            {
                "title": "Zabkása banánnal és áfonyával",
                "categories": ["reggeli"],
                "servings": 2,
                "healthy_score": 5,
                "kcal_per_serving": 390,
                "protein_g": 12.0,
                "carbs_g": 68.0,
                "fat_g": 7.0,
                "instructions": "A zabpelyhet tejjel felfőzzük, tetejére karikázott banán és friss áfonya kerül.",
                "ingredients": [
                    {"name": "zabpehely", "quantity": 120, "unit": "g", "is_staple": False},
                    {"name": "tej 2,8%", "quantity": 0.4, "unit": "l", "is_staple": False},
                    {"name": "banán", "quantity": 2, "unit": "db", "is_staple": False},
                    {"name": "áfonya", "quantity": 125, "unit": "g", "is_staple": False},
                ],
            },
            {
                "title": "Sonkás-sajtos rántotta kovászos kenyérrel",
                "categories": ["reggeli", "vacsora"],
                "servings": 2,
                "healthy_score": 4,
                "kcal_per_serving": 480,
                "protein_g": 34.0,
                "carbs_g": 26.0,
                "fat_g": 26.0,
                "instructions": "4-5 tojásból lágy rántotta, pirított kovászos kenyérrel.",
                "ingredients": [
                    {"name": "tojás", "quantity": 5, "unit": "db", "is_staple": False},
                    {"name": "gépsonka", "quantity": 100, "unit": "g", "is_staple": False},
                    {"name": "trappista vagy gouda sajt", "quantity": 80, "unit": "g", "is_staple": False},
                    {"name": "kovászos kenyér", "quantity": 0.5, "unit": "db", "is_staple": False},
                    {"name": "só", "quantity": 1, "unit": "csipet", "is_staple": True},
                ],
            },
            {
                "title": "Csirkepaprikás nokedlivel",
                "categories": ["ebed"],
                "servings": 4,
                "healthy_score": 3,
                "kcal_per_serving": 640,
                "protein_g": 46.0,
                "carbs_g": 58.0,
                "fat_g": 23.0,
                "instructions": "Klasszikus tejfölös csirkepaprikás házi vagy kész nokedlivel.",
                "ingredients": [
                    {"name": "csirkemell vagy csirkecomb filé", "quantity": 800, "unit": "g", "is_staple": False},
                    {"name": "vöröshagyma", "quantity": 2, "unit": "db", "is_staple": False},
                    {"name": "tejföl 20%", "quantity": 330, "unit": "g", "is_staple": False},
                    {"name": "friss nokedli", "quantity": 500, "unit": "g", "is_staple": False},
                    {"name": "pirospaprika", "quantity": 2, "unit": "ek", "is_staple": True},
                    {"name": "étolaj", "quantity": 2, "unit": "ek", "is_staple": True},
                ],
            },
            {
                "title": "Bolognai spagetti parmezánnal",
                "categories": ["ebed", "vacsora"],
                "servings": 4,
                "healthy_score": 3,
                "kcal_per_serving": 690,
                "protein_g": 38.0,
                "carbs_g": 74.0,
                "fat_g": 25.0,
                "instructions": "Darált marhahúsos paradicsomos ragu spagettivel és reszelt parmezánnal.",
                "ingredients": [
                    {"name": "darált marhahús", "quantity": 500, "unit": "g", "is_staple": False},
                    {"name": "spagetti tészta", "quantity": 500, "unit": "g", "is_staple": False},
                    {"name": "passzírozott paradicsom", "quantity": 500, "unit": "g", "is_staple": False},
                    {"name": "parmezán sajt", "quantity": 100, "unit": "g", "is_staple": False},
                    {"name": "vöröshagyma", "quantity": 1, "unit": "db", "is_staple": False},
                ],
            },
            {
                "title": "Cézár saláta grillezett csirkével",
                "categories": ["vacsora", "ebed"],
                "servings": 2,
                "healthy_score": 5,
                "kcal_per_serving": 460,
                "protein_g": 44.0,
                "carbs_g": 14.0,
                "fat_g": 24.0,
                "instructions": "Ropogós római saláta pirított csirkemellcsíkokkal és parmezánnal.",
                "ingredients": [
                    {"name": "római saláta", "quantity": 1, "unit": "db", "is_staple": False},
                    {"name": "csirkemell filé", "quantity": 400, "unit": "g", "is_staple": False},
                    {"name": "cézár öntet", "quantity": 1, "unit": "üveg", "is_staple": False},
                    {"name": "parmezán sajt", "quantity": 50, "unit": "g", "is_staple": False},
                ],
            },
        ]
        created_ids: list[int] = []
        for r in starters:
            cur = conn.execute(
                """
                INSERT INTO recipes (user_id, title, categories_json, servings, instructions, healthy_score, kcal_per_serving, protein_g, carbs_g, fat_g)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    r["title"],
                    json.dumps(r["categories"], ensure_ascii=False),
                    r["servings"],
                    r["instructions"],
                    r["healthy_score"],
                    r["kcal_per_serving"],
                    r["protein_g"],
                    r["carbs_g"],
                    r["fat_g"],
                ),
            )
            recipe_id = int(cur.lastrowid)
            created_ids.append(recipe_id)
            for ing in r["ingredients"]:
                conn.execute(
                    """
                    INSERT INTO recipe_ingredients (recipe_id, name, quantity, unit, is_staple, brand_hint)
                    VALUES (?, ?, ?, ?, ?, '')
                    """,
                    (recipe_id, ing["name"], ing["quantity"], ing["unit"], 1 if ing["is_staple"] else 0),
                )
        return created_ids

    # -------------------------------------------------------------------------
    # Felhasználók (Multi-User + BYOK + Demo Sandbox + Napi AI limit)
    # -------------------------------------------------------------------------
    def count_real_users(self) -> int:
        with self.connect() as conn:
            return int(
                conn.execute("SELECT COUNT(*) AS c FROM users WHERE is_demo = 0").fetchone()["c"]
            )

    def get_user_by_id(self, user_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (int(user_id),)).fetchone()
            return dict(row) if row else None

    def get_user_by_email(self, email: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM users WHERE lower(trim(email)) = lower(trim(?))", (email,)
            ).fetchone()
            return dict(row) if row else None

    def get_user_by_mcp_token(self, token: str) -> dict[str, Any] | None:
        clean = (token or "").strip()
        if not clean:
            return None
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM users WHERE mcp_token = ?", (clean,)).fetchone()
            return dict(row) if row else None

    def create_user(
        self,
        email: str,
        display_name: str,
        password_hash: str,
        is_admin: bool = False,
        is_demo: bool = False,
        mcp_token: str = "",
        force_id: int | None = None,
    ) -> dict[str, Any]:
        clean_email = email.strip().lower()
        clean_name = display_name.strip() or clean_email.split("@")[0]
        with self.connect() as conn:
            if force_id is not None:
                cur = conn.execute(
                    """
                    INSERT INTO users (id, email, display_name, password_hash, is_admin, is_demo, mcp_token)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        force_id,
                        clean_email,
                        clean_name,
                        password_hash,
                        1 if is_admin else 0,
                        1 if is_demo else 0,
                        mcp_token,
                    ),
                )
                uid = force_id
            else:
                cur = conn.execute(
                    """
                    INSERT INTO users (email, display_name, password_hash, is_admin, is_demo, mcp_token)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        clean_email,
                        clean_name,
                        password_hash,
                        1 if is_admin else 0,
                        1 if is_demo else 0,
                        mcp_token,
                    ),
                )
                uid = int(cur.lastrowid)

            # Új felhasználónak alap kamra-lista + 5 kezdő recept, ha még nincs neki
            has_staples = conn.execute(
                "SELECT COUNT(*) AS c FROM staples WHERE user_id = ?", (uid,)
            ).fetchone()["c"]
            if has_staples == 0:
                self._seed_default_staples(conn, uid)

            has_recipes = conn.execute(
                "SELECT COUNT(*) AS c FROM recipes WHERE user_id = ?", (uid,)
            ).fetchone()["c"]
            if has_recipes == 0:
                self._seed_starter_recipes(conn, uid)

        return self.get_user_by_id(uid) or {}

    def update_user_llm_settings(
        self,
        user_id: int,
        llm_provider: str,
        llm_model: str,
        llm_base_url: str = "",
        llm_api_key_enc: str | None = None,
    ) -> dict[str, Any]:
        with self.connect() as conn:
            if llm_api_key_enc is None:
                conn.execute(
                    """
                    UPDATE users
                    SET llm_provider = ?, llm_model = ?, llm_base_url = ?
                    WHERE id = ?
                    """,
                    (llm_provider.strip().lower(), llm_model.strip(), llm_base_url.strip(), user_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE users
                    SET llm_provider = ?, llm_model = ?, llm_base_url = ?, llm_api_key_enc = ?
                    WHERE id = ?
                    """,
                    (
                        llm_provider.strip().lower(),
                        llm_model.strip(),
                        llm_base_url.strip(),
                        llm_api_key_enc,
                        user_id,
                    ),
                )
        return self.get_user_by_id(user_id) or {}

    def rotate_user_mcp_token(self, user_id: int, new_token: str) -> dict[str, Any]:
        with self.connect() as conn:
            conn.execute("UPDATE users SET mcp_token = ? WHERE id = ?", (new_token, user_id))
        return self.get_user_by_id(user_id) or {}

    # -------------------------------------------------------------------------
    # 🏠 Családi / Háztartási fiók összekapcsolás (közös Kifli + receptek + AI kulcs)
    # -------------------------------------------------------------------------
    @staticmethod
    def effective_workspace_id(user: dict[str, Any] | None) -> int:
        if not user:
            return 1
        owner_id = user.get("household_owner_id")
        return int(owner_id) if owner_id else int(user["id"])

    def _generate_household_code(self) -> str:
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        return "".join(secrets.choice(alphabet) for _ in range(6))

    def get_household_info(self, user_id: int) -> dict[str, Any]:
        user = self.get_user_by_id(user_id)
        if not user:
            raise ValueError("Felhasználó nem található.")
        owner_id = self.effective_workspace_id(user)
        owner = self.get_user_by_id(owner_id) or user

        join_code = (owner.get("household_join_code") or "").strip()
        if not join_code and not owner.get("is_demo"):
            join_code = self._generate_household_code()
            with self.connect() as conn:
                conn.execute(
                    "UPDATE users SET household_join_code = ? WHERE id = ?",
                    (join_code, owner_id),
                )

        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, email, display_name, household_owner_id
                FROM users
                WHERE id = ? OR household_owner_id = ?
                ORDER BY CASE WHEN id = ? THEN 0 ELSE 1 END, id ASC
                """,
                (owner_id, owner_id, owner_id),
            ).fetchall()

        members = [
            {
                "id": int(r["id"]),
                "email": r["email"],
                "display_name": r["display_name"],
                "is_owner": int(r["id"]) == owner_id,
                "is_me": int(r["id"]) == int(user_id),
            }
            for r in rows
        ]
        return {
            "workspace_user_id": owner_id,
            "is_owner": int(user_id) == owner_id,
            "owner_name": owner["display_name"],
            "join_code": join_code,
            "members": members,
        }

    def rotate_household_join_code(self, user_id: int) -> dict[str, Any]:
        user = self.get_user_by_id(user_id)
        if not user:
            raise ValueError("Felhasználó nem található.")
        owner_id = self.effective_workspace_id(user)
        if int(user_id) != owner_id:
            raise ValueError("Csak a háztartás tulajdonosa generálhat új meghívókódot.")
        new_code = self._generate_household_code()
        with self.connect() as conn:
            conn.execute(
                "UPDATE users SET household_join_code = ? WHERE id = ?",
                (new_code, owner_id),
            )
        return self.get_household_info(user_id)

    def join_household_by_code(self, user_id: int, join_code: str) -> dict[str, Any]:
        clean = join_code.strip().upper()
        if not clean:
            raise ValueError("Add meg a 6 karakteres háztartási csatlakozási kódot!")
        me = self.get_user_by_id(user_id)
        if not me or me.get("is_demo"):
            raise ValueError("Demo fiók nem csatlakozhat háztartáshoz.")
        with self.connect() as conn:
            target = conn.execute(
                "SELECT id, is_demo, household_owner_id FROM users WHERE upper(household_join_code) = ?",
                (clean,),
            ).fetchone()
            if not target or target["is_demo"]:
                raise ValueError("Nem található háztartás ezzel a kóddal.")
            target_owner_id = int(target["household_owner_id"] or target["id"])
            if target_owner_id == int(user_id):
                raise ValueError("Ez a saját háztartásod kódja!")
            # Ha már csatlakoztak hozzánk, ők is költözzenek át az új közös tulajdonos alá (ne legyen 2-szintű lánc!)
            conn.execute(
                "UPDATE users SET household_owner_id = ? WHERE id = ? OR household_owner_id = ?",
                (target_owner_id, int(user_id), int(user_id)),
            )
        return self.get_household_info(user_id)

    def leave_or_remove_from_household(
        self, actor_user_id: int, target_member_id: int | None = None
    ) -> dict[str, Any]:
        actor = self.get_user_by_id(actor_user_id)
        if not actor:
            raise ValueError("Felhasználó nem található.")
        owner_id = self.effective_workspace_id(actor)
        target_id = int(target_member_id) if target_member_id is not None else int(actor_user_id)

        if target_id == owner_id:
            raise ValueError("A háztartás tulajdonosa nem távolítható el.")
        if target_id != int(actor_user_id) and int(actor_user_id) != owner_id:
            raise ValueError("Csak a háztartás tulajdonosa távolíthat el más tagot.")

        with self.connect() as conn:
            conn.execute(
                "UPDATE users SET household_owner_id = NULL WHERE id = ?",
                (target_id,),
            )
        return self.get_household_info(actor_user_id)

    def ensure_demo_user(self, password_hash: str, mcp_token: str) -> dict[str, Any]:
        existing = self.get_user_by_email("demo@kifli.otthon")
        if existing:
            return existing

        # Ha még nincs 1-es user (első indítás), a demo user kapjon >= 2-es ID-t, hogy az 1-es maradjon a tulajé!
        with self.connect() as conn:
            max_id = conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM users").fetchone()["m"]
            target_id = max(2, int(max_id) + 1)

        demo = self.create_user(
            email="demo@kifli.otthon",
            display_name="Kifli Demo Vendég",
            password_hash=password_hash,
            is_admin=False,
            is_demo=True,
            mcp_token=mcp_token,
            force_id=target_id,
        )
        uid = int(demo["id"])

        # Gazdag demó tartalom: 2 kedvenc termék (hogy a Sajátmárka popup azonnal éljen!),
        # 2 háztartási tétel és egy kész heti menü!
        self.save_product_preference("tej 2,8%", "16321", "Magyar Tej ESL Tej 2,8%", user_id=uid)
        self.save_product_preference(
            "papírzsebkendő", "97249", "Zewa Deluxe Camomile 3 rétegű papírzsebkendő", user_id=uid
        )
        self.add_general_item("Papírzsebkendő", 1, "csomag", "Zewa Deluxe", user_id=uid)
        self.add_general_item("Mosogatógép kapszula", 1, "csomag", "Finish Quantum", user_id=uid)

        demo_recipes = self.list_recipes(user_id=uid)
        by_title = {r["title"]: r for r in demo_recipes}
        zab = by_title.get("Zabkása banánnal és áfonyával")
        rant = by_title.get("Sonkás-sajtos rántotta kovászos kenyérrel")
        pap = by_title.get("Csirkepaprikás nokedlivel")
        bol = by_title.get("Bolognai spagetti parmezánnal")
        cez = by_title.get("Cézár saláta grillezett csirkével")

        if zab and rant and pap and bol and cez:
            self.set_weekly_meal_slots_manual(["hetfo", "kedd", "pentek"], "reggeli", recipe_id=zab["id"], user_id=uid)
            self.set_weekly_meal_slots_manual(["szerda", "csutortok", "szombat", "vasarnap"], "reggeli", recipe_id=rant["id"], user_id=uid)
            self.set_weekly_meal_slots_manual(["hetfo", "kedd"], "ebed", recipe_id=pap["id"], user_id=uid)
            self.set_weekly_meal_slots_manual(["szerda", "csutortok"], "ebed", recipe_id=bol["id"], user_id=uid)
            self.set_weekly_meal_slots_manual(["pentek", "szombat"], "ebed", recipe_id=cez["id"], user_id=uid)
            self.set_weekly_meal_slots_manual(["hetfo", "szerda", "pentek"], "vacsora", recipe_id=cez["id"], user_id=uid)
            self.set_weekly_meal_slots_manual(["kedd", "csutortok", "vasarnap"], "vacsora", recipe_id=rant["id"], user_id=uid)
            # 2 nyilvános közösségi minta-recept, hogy a Recept válogatás azonnal éljen
            self.set_recipe_visibility(pap["id"], True, user_id=uid)
            self.set_recipe_visibility(cez["id"], True, user_id=uid)

        self.update_planner_settings({"weekly_budget_ft": 45000}, user_id=uid)
        return demo

    def get_daily_ai_usage(self, user_id: int) -> int:
        today_iso = dt.date.today().isoformat()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT call_count FROM ai_usage_daily WHERE user_id = ? AND day_iso = ?",
                (int(user_id), today_iso),
            ).fetchone()
            return int(row["call_count"]) if row else 0

    def increment_daily_ai_usage(self, user_id: int) -> int:
        today_iso = dt.date.today().isoformat()
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO ai_usage_daily (user_id, day_iso, call_count)
                VALUES (?, ?, 1)
                ON CONFLICT(user_id, day_iso) DO UPDATE SET
                    call_count = call_count + 1
                """,
                (int(user_id), today_iso),
            )
            row = conn.execute(
                "SELECT call_count FROM ai_usage_daily WHERE user_id = ? AND day_iso = ?",
                (int(user_id), today_iso),
            ).fetchone()
            return int(row["call_count"])

    # -------------------------------------------------------------------------
    # Receptek
    # -------------------------------------------------------------------------
    def list_recipes(self, category: str | None = None, user_id: int = 1) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM recipes WHERE user_id = ? ORDER BY title COLLATE NOCASE",
                (int(user_id),),
            ).fetchall()
            result: list[dict[str, Any]] = []
            for row in rows:
                cats = json.loads(row["categories_json"])
                if category and category not in cats:
                    continue
                ings = conn.execute(
                    "SELECT id, name, quantity, unit, is_staple, brand_hint FROM recipe_ingredients WHERE recipe_id = ? ORDER BY id",
                    (row["id"],),
                ).fetchall()
                result.append(
                    {
                        "id": row["id"],
                        "title": row["title"],
                        "categories": cats,
                        "servings": row["servings"],
                        "instructions": row["instructions"],
                        "source_url": row["source_url"],
                        "image_url": row["image_url"] or "",
                        "healthy_score": max(1, min(5, int(row["healthy_score"] or 3))),
                        "kcal_per_serving": max(0, int(row["kcal_per_serving"] or 0)),
                        "protein_g": round(max(0.0, float(row["protein_g"] or 0)), 1),
                        "carbs_g": round(max(0.0, float(row["carbs_g"] or 0)), 1),
                        "fat_g": round(max(0.0, float(row["fat_g"] or 0)), 1),
                        "is_public": bool(row["is_public"]),
                        "copied_count": int(row["copied_count"] or 0),
                        "pairing_mode": (row["pairing_mode"] or "none") if ("pairing_mode" in row.keys()) else "none",
                        "default_pairing_key": (row["default_pairing_key"] or "") if ("default_pairing_key" in row.keys()) else "",
                        "ingredients": [
                            {
                                "id": i["id"],
                                "name": i["name"],
                                "quantity": i["quantity"],
                                "unit": i["unit"],
                                "is_staple": bool(i["is_staple"]),
                                "brand_hint": i["brand_hint"],
                            }
                            for i in ings
                        ],
                    }
                )
            return result

    def create_or_update_recipe(
        self,
        title: str,
        categories: list[str],
        ingredients: list[dict[str, Any]],
        servings: int = 2,
        instructions: str = "",
        source_url: str = "",
        recipe_id: int | None = None,
        image_url: str | None = None,
        healthy_score: int = 3,
        kcal_per_serving: int | None = None,
        protein_g: float | None = None,
        carbs_g: float | None = None,
        fat_g: float | None = None,
        is_public: bool | None = None,
        pairing_mode: str | None = None,
        default_pairing_key: str | None = None,
        user_id: int = 1,
    ) -> dict[str, Any]:
        valid_cats = [c for c in categories if c in MEAL_TYPES] or ["ebed"]
        clamped_score = max(1, min(5, int(healthy_score or 3)))
        staples_set = {s["key"] for s in self.list_staples(user_id=user_id)}
        with self.connect() as conn:
            if recipe_id is not None:
                prev = conn.execute(
                    "SELECT image_url, kcal_per_serving, protein_g, carbs_g, fat_g, is_public, pairing_mode, default_pairing_key FROM recipes WHERE id = ? AND user_id = ?",
                    (recipe_id, int(user_id)),
                ).fetchone()
                if not prev:
                    raise ValueError(f"Nem található recept ezzel az ID-val: {recipe_id}")
                final_image_url = prev["image_url"] if image_url is None else image_url.strip()
                final_kcal = (
                    int(prev["kcal_per_serving"] or 0)
                    if kcal_per_serving is None
                    else max(0, int(kcal_per_serving))
                )
                final_protein = (
                    float(prev["protein_g"] or 0)
                    if protein_g is None
                    else round(max(0.0, float(protein_g)), 1)
                )
                final_carbs = (
                    float(prev["carbs_g"] or 0)
                    if carbs_g is None
                    else round(max(0.0, float(carbs_g)), 1)
                )
                final_fat = (
                    float(prev["fat_g"] or 0)
                    if fat_g is None
                    else round(max(0.0, float(fat_g)), 1)
                )
                final_public = (
                    int(prev["is_public"] or 0)
                    if is_public is None
                    else (1 if is_public else 0)
                )
                final_pmode = (
                    (prev["pairing_mode"] or "none")
                    if pairing_mode is None
                    else (pairing_mode if pairing_mode in PAIRING_MODES else "none")
                )
                final_pkey = (
                    (prev["default_pairing_key"] or "")
                    if default_pairing_key is None
                    else default_pairing_key.strip()
                )
                if final_pmode == "none":
                    final_pkey = ""

                conn.execute(
                    """
                    UPDATE recipes
                    SET title = ?, categories_json = ?, servings = ?, instructions = ?, source_url = ?,
                        image_url = ?, healthy_score = ?, kcal_per_serving = ?, protein_g = ?, carbs_g = ?, fat_g = ?, is_public = ?,
                        pairing_mode = ?, default_pairing_key = ?
                    WHERE id = ? AND user_id = ?
                    """,
                    (
                        title.strip(),
                        json.dumps(valid_cats, ensure_ascii=False),
                        max(1, int(servings)),
                        instructions.strip(),
                        source_url.strip(),
                        final_image_url,
                        clamped_score,
                        final_kcal,
                        final_protein,
                        final_carbs,
                        final_fat,
                        final_public,
                        final_pmode,
                        final_pkey,
                        recipe_id,
                        int(user_id),
                    ),
                )
                conn.execute("DELETE FROM recipe_ingredients WHERE recipe_id = ?", (recipe_id,))
                rid = recipe_id
            else:
                new_pmode = pairing_mode if pairing_mode in PAIRING_MODES else "none"
                new_pkey = (default_pairing_key or "").strip() if new_pmode != "none" else ""
                cur = conn.execute(
                    """
                    INSERT INTO recipes (user_id, title, categories_json, servings, instructions, source_url, image_url, healthy_score, kcal_per_serving, protein_g, carbs_g, fat_g, is_public, pairing_mode, default_pairing_key)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        int(user_id),
                        title.strip(),
                        json.dumps(valid_cats, ensure_ascii=False),
                        max(1, int(servings)),
                        instructions.strip(),
                        source_url.strip(),
                        (image_url or "").strip(),
                        clamped_score,
                        max(0, int(kcal_per_serving or 0)),
                        round(max(0.0, float(protein_g or 0)), 1),
                        round(max(0.0, float(carbs_g or 0)), 1),
                        round(max(0.0, float(fat_g or 0)), 1),
                        1 if is_public else 0,
                        new_pmode,
                        new_pkey,
                    ),
                )
                rid = int(cur.lastrowid)

            for ing in ingredients:
                name = str(ing.get("name", "")).strip()
                if not name:
                    continue
                is_staple = bool(ing.get("is_staple", False)) or (normalize_key(name) in staples_set)
                conn.execute(
                    """
                    INSERT INTO recipe_ingredients (recipe_id, name, quantity, unit, is_staple, brand_hint)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        rid,
                        name,
                        float(ing.get("quantity", 1) or 1),
                        str(ing.get("unit", "db") or "db").strip(),
                        1 if is_staple else 0,
                        str(ing.get("brand_hint", "") or "").strip(),
                    ),
                )
        matches = [r for r in self.list_recipes(user_id=user_id) if r["id"] == rid]
        return matches[0]

    def set_recipe_image(self, recipe_id: int, image_url: str, user_id: int = 1) -> dict[str, Any]:
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE recipes SET image_url = ? WHERE id = ? AND user_id = ?",
                (image_url.strip(), int(recipe_id), int(user_id)),
            )
            if cur.rowcount == 0:
                raise ValueError(f"Nem található recept ezzel az ID-val: {recipe_id}")
        return [r for r in self.list_recipes(user_id=user_id) if r["id"] == int(recipe_id)][0]

    def set_recipe_healthy_score(
        self, recipe_id: int, healthy_score: int, user_id: int = 1
    ) -> dict[str, Any]:
        clamped = max(1, min(5, int(healthy_score)))
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE recipes SET healthy_score = ? WHERE id = ? AND user_id = ?",
                (clamped, int(recipe_id), int(user_id)),
            )
            if cur.rowcount == 0:
                raise ValueError(f"Nem található recept ezzel az ID-val: {recipe_id}")
        return [r for r in self.list_recipes(user_id=user_id) if r["id"] == int(recipe_id)][0]

    def set_recipe_macros(
        self,
        recipe_id: int,
        kcal_per_serving: int,
        protein_g: float,
        carbs_g: float,
        fat_g: float,
        user_id: int = 1,
    ) -> dict[str, Any]:
        with self.connect() as conn:
            cur = conn.execute(
                """
                UPDATE recipes
                SET kcal_per_serving = ?, protein_g = ?, carbs_g = ?, fat_g = ?
                WHERE id = ? AND user_id = ?
                """,
                (
                    max(0, int(kcal_per_serving)),
                    round(max(0.0, float(protein_g)), 1),
                    round(max(0.0, float(carbs_g)), 1),
                    round(max(0.0, float(fat_g)), 1),
                    int(recipe_id),
                    int(user_id),
                ),
            )
            if cur.rowcount == 0:
                raise ValueError(f"Nem található recept ezzel az ID-val: {recipe_id}")
        return [r for r in self.list_recipes(user_id=user_id) if r["id"] == int(recipe_id)][0]

    def set_recipe_visibility(
        self, recipe_id: int, is_public: bool, user_id: int = 1
    ) -> dict[str, Any]:
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE recipes SET is_public = ? WHERE id = ? AND user_id = ?",
                (1 if is_public else 0, int(recipe_id), int(user_id)),
            )
            if cur.rowcount == 0:
                raise ValueError(f"Nem található recept ezzel az ID-val: {recipe_id}")
        return [r for r in self.list_recipes(user_id=user_id) if r["id"] == int(recipe_id)][0]

    def list_community_recipes(
        self,
        category: str | None = None,
        search: str = "",
        current_user_id: int = 1,
    ) -> list[dict[str, Any]]:
        q = normalize_key(search)
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT r.*, COALESCE(u.display_name, 'Közösségi tag') AS author_name
                FROM recipes r
                LEFT JOIN users u ON u.id = r.user_id
                WHERE r.is_public = 1
                ORDER BY r.copied_count DESC, r.id DESC
                LIMIT 100
                """
            ).fetchall()
            result: list[dict[str, Any]] = []
            for row in rows:
                cats = json.loads(row["categories_json"])
                if category and category not in cats:
                    continue
                ings = conn.execute(
                    "SELECT id, name, quantity, unit, is_staple, brand_hint FROM recipe_ingredients WHERE recipe_id = ? ORDER BY id",
                    (row["id"],),
                ).fetchall()
                ing_list = [
                    {
                        "id": i["id"],
                        "name": i["name"],
                        "quantity": i["quantity"],
                        "unit": i["unit"],
                        "is_staple": bool(i["is_staple"]),
                        "brand_hint": i["brand_hint"],
                    }
                    for i in ings
                ]
                if q:
                    haystack = normalize_key(
                        row["title"] + " " + " ".join(i["name"] for i in ing_list) + " " + (row["author_name"] or "")
                    )
                    if q not in haystack:
                        continue
                result.append(
                    {
                        "id": row["id"],
                        "title": row["title"],
                        "categories": cats,
                        "servings": row["servings"],
                        "instructions": row["instructions"],
                        "source_url": row["source_url"],
                        "image_url": row["image_url"] or "",
                        "healthy_score": max(1, min(5, int(row["healthy_score"] or 3))),
                        "kcal_per_serving": max(0, int(row["kcal_per_serving"] or 0)),
                        "protein_g": round(max(0.0, float(row["protein_g"] or 0)), 1),
                        "carbs_g": round(max(0.0, float(row["carbs_g"] or 0)), 1),
                        "fat_g": round(max(0.0, float(row["fat_g"] or 0)), 1),
                        "is_public": True,
                        "copied_count": int(row["copied_count"] or 0),
                        "pairing_mode": (row["pairing_mode"] or "none") if ("pairing_mode" in row.keys()) else "none",
                        "default_pairing_key": (row["default_pairing_key"] or "") if ("default_pairing_key" in row.keys()) else "",
                        "author_name": row["author_name"] or "Közösségi tag",
                        "is_mine": int(row["user_id"]) == int(current_user_id),
                        "ingredients": ing_list,
                    }
                )
            return result

    def copy_public_recipe_to_user(
        self, source_recipe_id: int, target_user_id: int
    ) -> dict[str, Any]:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM recipes WHERE id = ? AND is_public = 1",
                (int(source_recipe_id),),
            ).fetchone()
            if not row:
                raise ValueError("Ez a recept nem található vagy már nem nyilvános.")
            ings = conn.execute(
                "SELECT name, quantity, unit, is_staple, brand_hint FROM recipe_ingredients WHERE recipe_id = ? ORDER BY id",
                (row["id"],),
            ).fetchall()
            conn.execute(
                "UPDATE recipes SET copied_count = copied_count + 1 WHERE id = ?",
                (row["id"],),
            )
            source_data = dict(row)
            ing_dicts = [dict(i) for i in ings]

        return self.create_or_update_recipe(
            title=source_data["title"],
            categories=json.loads(source_data["categories_json"]),
            servings=int(source_data["servings"] or 2),
            instructions=source_data["instructions"] or "",
            source_url=source_data["source_url"] or "",
            image_url=source_data["image_url"] or "",
            healthy_score=int(source_data["healthy_score"] or 3),
            kcal_per_serving=int(source_data["kcal_per_serving"] or 0),
            protein_g=float(source_data["protein_g"] or 0),
            carbs_g=float(source_data["carbs_g"] or 0),
            fat_g=float(source_data["fat_g"] or 0),
            is_public=False,
            pairing_mode=source_data.get("pairing_mode") or "none",
            default_pairing_key=source_data.get("default_pairing_key") or "",
            ingredients=ing_dicts,
            user_id=int(target_user_id),
        )

    # -------------------------------------------------------------------------
    # 🥐🍚 Cserélhető Kísérők (Köretek & Pékáruk) tár
    # -------------------------------------------------------------------------
    def list_pairings(
        self, kind: str | None = None, user_id: int = 1
    ) -> list[dict[str, Any]]:
        clean_kind = (kind or "").strip().lower()
        items: list[dict[str, Any]] = [
            {**p, "is_custom": False}
            for p in BUILTIN_PAIRINGS
            if not clean_kind or p["kind"] == clean_kind
        ]
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM custom_pairings WHERE user_id = ? ORDER BY id ASC",
                (int(user_id),),
            ).fetchall()
            for r in rows:
                if clean_kind and r["kind"] != clean_kind:
                    continue
                items.append(
                    {
                        "id": int(r["id"]),
                        "key": r["key"],
                        "kind": r["kind"],
                        "title": r["title"],
                        "emoji": r["emoji"] or ("🥐" if r["kind"] == "bread" else "🍚"),
                        "kcal_per_serving": int(r["kcal_per_serving"] or 0),
                        "protein_g": round(float(r["protein_g"] or 0), 1),
                        "carbs_g": round(float(r["carbs_g"] or 0), 1),
                        "fat_g": round(float(r["fat_g"] or 0), 1),
                        "ingredients": json.loads(r["ingredients_json"] or "[]"),
                        "is_custom": True,
                    }
                )
        return items

    def get_pairings_by_key(self, user_id: int = 1) -> dict[str, dict[str, Any]]:
        return {p["key"]: p for p in self.list_pairings(user_id=user_id)}

    def create_custom_pairing(
        self,
        title: str,
        kind: str,
        ingredients: list[dict[str, Any]],
        emoji: str = "",
        kcal_per_serving: int = 0,
        protein_g: float = 0.0,
        carbs_g: float = 0.0,
        fat_g: float = 0.0,
        user_id: int = 1,
    ) -> dict[str, Any]:
        clean_title = title.strip()
        if not clean_title:
            raise ValueError("Adj meg nevet az egyéni köretnek / pékárunak!")
        clean_kind = "bread" if kind.strip().lower() == "bread" else "side"
        slug_base = normalize_key(clean_title).replace(" ", "_") or "egyeni"
        key = f"custom_{slug_base}"
        clean_ings = [
            {
                "name": str(i.get("name", "")).strip(),
                "quantity": float(i.get("quantity", 1) or 1),
                "unit": str(i.get("unit", "g") or "g").strip(),
                "is_staple": bool(i.get("is_staple", False)),
            }
            for i in ingredients
            if str(i.get("name", "")).strip()
        ]
        if not clean_ings:
            clean_ings = [{"name": clean_title.lower(), "quantity": 1, "unit": "db", "is_staple": False}]
        final_emoji = emoji.strip() or ("🥐" if clean_kind == "bread" else "🍚")
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO custom_pairings (user_id, key, kind, title, emoji, kcal_per_serving, protein_g, carbs_g, fat_g, ingredients_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, key) DO UPDATE SET
                    kind = excluded.kind,
                    title = excluded.title,
                    emoji = excluded.emoji,
                    kcal_per_serving = excluded.kcal_per_serving,
                    protein_g = excluded.protein_g,
                    carbs_g = excluded.carbs_g,
                    fat_g = excluded.fat_g,
                    ingredients_json = excluded.ingredients_json
                """,
                (
                    int(user_id),
                    key,
                    clean_kind,
                    clean_title,
                    final_emoji,
                    max(0, int(kcal_per_serving or 0)),
                    round(max(0.0, float(protein_g or 0)), 1),
                    round(max(0.0, float(carbs_g or 0)), 1),
                    round(max(0.0, float(fat_g or 0)), 1),
                    json.dumps(clean_ings, ensure_ascii=False),
                ),
            )
        return self.get_pairings_by_key(user_id=user_id)[key]

    def delete_custom_pairing(self, key: str, user_id: int = 1) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM custom_pairings WHERE user_id = ? AND key = ?",
                (int(user_id), key.strip()),
            )
            return cur.rowcount > 0

    def delete_recipe(self, recipe_id: int, user_id: int = 1) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM recipes WHERE id = ? AND user_id = ?", (recipe_id, int(user_id))
            )
            return cur.rowcount > 0

    # -------------------------------------------------------------------------
    # Általános / Háztartási egyszeri lista (Anti-loop állapotgéppel!)
    # -------------------------------------------------------------------------
    def list_general_items(
        self, include_ordered: bool = False, user_id: int = 1
    ) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if include_ordered:
                rows = conn.execute(
                    "SELECT * FROM general_items WHERE user_id = ? ORDER BY created_at DESC LIMIT 100",
                    (int(user_id),),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM general_items WHERE user_id = ? AND status IN ('PENDING', 'IN_CART') ORDER BY status DESC, id ASC",
                    (int(user_id),),
                ).fetchall()
            return [dict(r) for r in rows]

    def add_general_item(
        self,
        name: str,
        quantity: float = 1.0,
        unit: str = "db",
        brand_hint: str = "",
        user_id: int = 1,
    ) -> dict[str, Any]:
        clean_name = name.strip()
        clean_unit = (unit or "db").strip()
        clean_brand = (brand_hint or "").strip()
        with self.connect() as conn:
            existing = conn.execute(
                """
                SELECT * FROM general_items
                WHERE user_id = ?
                  AND status = 'PENDING'
                  AND lower(trim(name)) = lower(?)
                  AND lower(trim(unit)) = lower(?)
                  AND lower(trim(brand_hint)) = lower(?)
                """,
                (int(user_id), clean_name, clean_unit, clean_brand),
            ).fetchone()
            if existing:
                new_qty = float(existing["quantity"]) + float(quantity)
                conn.execute(
                    "UPDATE general_items SET quantity = ? WHERE id = ?",
                    (new_qty, existing["id"]),
                )
                item_id = int(existing["id"])
            else:
                cur = conn.execute(
                    """
                    INSERT INTO general_items (user_id, name, quantity, unit, brand_hint, status)
                    VALUES (?, ?, ?, ?, ?, 'PENDING')
                    """,
                    (int(user_id), clean_name, float(quantity), clean_unit, clean_brand),
                )
                item_id = int(cur.lastrowid)
            row = conn.execute("SELECT * FROM general_items WHERE id = ?", (item_id,)).fetchone()
            return dict(row)

    def mark_general_items_in_cart(
        self, carted_items: list[dict[str, Any]], user_id: int = 1
    ) -> list[dict[str, Any]]:
        now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
        updated: list[dict[str, Any]] = []
        with self.connect() as conn:
            for entry in carted_items:
                item_id = int(entry["id"])
                pid = str(entry.get("kifli_product_id", "") or "").strip()
                pname = str(entry.get("kifli_product_name", "") or "").strip()
                conn.execute(
                    """
                    UPDATE general_items
                    SET status = 'IN_CART',
                        kifli_product_id = ?,
                        kifli_product_name = ?,
                        carted_at = ?
                    WHERE id = ? AND user_id = ? AND status = 'PENDING'
                    """,
                    (pid, pname, now_iso, item_id, int(user_id)),
                )
                row = conn.execute(
                    "SELECT * FROM general_items WHERE id = ? AND user_id = ?",
                    (item_id, int(user_id)),
                ).fetchone()
                if row:
                    updated.append(dict(row))
        return updated

    def finalize_order_and_clear_general_items(
        self,
        kifli_order_id: str | None = None,
        include_pending_if_forced: bool = False,
        user_id: int = 1,
    ) -> dict[str, Any]:
        now_iso = dt.datetime.now(dt.timezone.utc).isoformat()
        with self.connect() as conn:
            if kifli_order_id:
                already = conn.execute(
                    "SELECT 1 FROM processed_kifli_orders WHERE user_id = ? AND order_id = ?",
                    (int(user_id), str(kifli_order_id)),
                ).fetchone()
                if already:
                    return {"cleared_count": 0, "already_processed": True}
                conn.execute(
                    "INSERT INTO processed_kifli_orders (user_id, order_id, processed_at) VALUES (?, ?, ?)",
                    (int(user_id), str(kifli_order_id), now_iso),
                )

            target_statuses = ("IN_CART", "PENDING") if include_pending_if_forced else ("IN_CART",)
            placeholders = ",".join("?" for _ in target_statuses)
            rows = conn.execute(
                f"SELECT id, name, brand_hint FROM general_items WHERE user_id = ? AND status IN ({placeholders})",
                (int(user_id), *target_statuses),
            ).fetchall()
            cleared_items = [dict(r) for r in rows]

            conn.execute(
                f"""
                UPDATE general_items
                SET status = 'ORDERED', ordered_at = ?
                WHERE user_id = ? AND status IN ({placeholders})
                """,
                (now_iso, int(user_id), *target_statuses),
            )

            week_key = current_week_monday()
            conn.execute(
                """
                UPDATE weekly_plans
                SET status = 'ORDERED', adhoc_items_json = '[]', updated_at = ?
                WHERE user_id = ? AND week_start = ?
                """,
                (now_iso, int(user_id), week_key),
            )
            return {
                "cleared_count": len(cleared_items),
                "cleared_items": cleared_items,
                "already_processed": False,
            }

    def revert_in_cart_general_items_to_pending(self, user_id: int = 1) -> int:
        with self.connect() as conn:
            cur = conn.execute(
                """
                UPDATE general_items
                SET status = 'PENDING', carted_at = NULL
                WHERE user_id = ? AND status = 'IN_CART'
                """,
                (int(user_id),),
            )
            return cur.rowcount

    def delete_general_item(self, item_id: int, user_id: int = 1) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM general_items WHERE id = ? AND user_id = ?",
                (item_id, int(user_id)),
            )
            return cur.rowcount > 0

    # -------------------------------------------------------------------------
    # Kamra-alapanyagok & Kedvenc Kifli márkák memóriája
    # -------------------------------------------------------------------------
    def list_staples(self, user_id: int = 1) -> list[dict[str, str]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT key, display_name FROM staples WHERE user_id = ? ORDER BY display_name",
                (int(user_id),),
            ).fetchall()
            return [dict(r) for r in rows]

    def add_staple(self, name: str, user_id: int = 1) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO staples (user_id, key, display_name) VALUES (?, ?, ?)",
                (int(user_id), normalize_key(name), name.strip()),
            )

    def delete_staple(self, key: str, user_id: int = 1) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM staples WHERE user_id = ? AND key = ?",
                (int(user_id), normalize_key(key)),
            )
            return cur.rowcount > 0

    def list_product_preferences(self, user_id: int = 1) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM product_preferences WHERE user_id = ? ORDER BY ingredient_label COLLATE NOCASE",
                (int(user_id),),
            ).fetchall()
            return [dict(r) for r in rows]

    def save_product_preference(
        self,
        ingredient_name: str,
        kifli_product_id: str,
        kifli_product_name: str,
        user_id: int = 1,
    ) -> dict[str, Any]:
        key = normalize_key(ingredient_name)
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO product_preferences (user_id, ingredient_key, ingredient_label, kifli_product_id, kifli_product_name, updated_at)
                VALUES (?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(user_id, ingredient_key) DO UPDATE SET
                    ingredient_label = excluded.ingredient_label,
                    kifli_product_id = excluded.kifli_product_id,
                    kifli_product_name = excluded.kifli_product_name,
                    updated_at = datetime('now')
                """,
                (
                    int(user_id),
                    key,
                    ingredient_name.strip(),
                    str(kifli_product_id).strip(),
                    kifli_product_name.strip(),
                ),
            )
            row = conn.execute(
                "SELECT * FROM product_preferences WHERE user_id = ? AND ingredient_key = ?",
                (int(user_id), key),
            ).fetchone()
            return dict(row)

    def delete_product_preference(self, ingredient_key: str, user_id: int = 1) -> bool:
        with self.connect() as conn:
            cur = conn.execute(
                "DELETE FROM product_preferences WHERE user_id = ? AND ingredient_key = ?",
                (int(user_id), normalize_key(ingredient_key)),
            )
            return cur.rowcount > 0

    # -------------------------------------------------------------------------
    # Heti Menüterv & Összesített Bevásárlólista
    # -------------------------------------------------------------------------
    def get_weekly_plan(
        self, week_start: str | None = None, user_id: int = 1
    ) -> dict[str, Any] | None:
        wk = week_start or current_week_monday()
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM weekly_plans WHERE user_id = ? AND week_start = ?",
                (int(user_id), wk),
            ).fetchone()
            if not row:
                return None
            return {
                "week_start": row["week_start"],
                "status": row["status"],
                "days": json.loads(row["plan_json"]),
                "adhoc_items": json.loads(row["adhoc_items_json"]),
                "recommendation_note": row["recommendation_note"],
                "updated_at": row["updated_at"],
            }

    def save_weekly_plan(
        self,
        days: dict[str, Any],
        week_start: str | None = None,
        status: str = "DRAFT",
        adhoc_items: list[dict[str, Any]] | None = None,
        recommendation_note: str = "",
        user_id: int = 1,
    ) -> dict[str, Any]:
        wk = week_start or current_week_monday()
        existing = self.get_weekly_plan(wk, user_id=user_id)
        final_adhoc = (
            adhoc_items
            if adhoc_items is not None
            else (existing["adhoc_items"] if existing else [])
        )
        final_note = recommendation_note or (existing["recommendation_note"] if existing else "")
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO weekly_plans (user_id, week_start, status, plan_json, adhoc_items_json, recommendation_note, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(user_id, week_start) DO UPDATE SET
                    status = excluded.status,
                    plan_json = excluded.plan_json,
                    adhoc_items_json = excluded.adhoc_items_json,
                    recommendation_note = excluded.recommendation_note,
                    updated_at = datetime('now')
                """,
                (
                    int(user_id),
                    wk,
                    status,
                    json.dumps(days, ensure_ascii=False),
                    json.dumps(final_adhoc, ensure_ascii=False),
                    final_note,
                ),
            )
        return self.get_weekly_plan(wk, user_id=user_id) or {}

    def update_weekly_meal_slot(
        self,
        day_key: str,
        meal_type: str,
        title: str,
        recipe_id: int | None = None,
        is_recommendation: bool = False,
        custom_ingredients: list[dict[str, Any]] | None = None,
        pairing_key: str | None = None,
        week_start: str | None = None,
        user_id: int = 1,
    ) -> dict[str, Any]:
        wk = week_start or current_week_monday()
        plan = self.get_weekly_plan(wk, user_id=user_id)
        days = plan["days"] if plan else {d[0]: {} for d in DAYS_HU}
        day_norm = strip_accents(day_key.lower().strip())
        valid_day_keys = {d[0] for d in DAYS_HU}
        if day_norm not in valid_day_keys:
            raise ValueError(f"Ismeretlen nap: {day_key}. Választható: {', '.join(valid_day_keys)}")
        meal_norm = strip_accents(meal_type.lower().strip())
        if meal_norm not in MEAL_TYPES:
            raise ValueError(f"Ismeretlen étkezés: {meal_type}. Választható: reggeli, ebed, vacsora")

        resolved_pairing = (pairing_key or "").strip() if pairing_key is not None else None
        if resolved_pairing is None and recipe_id is not None:
            rec_match = next(
                (r for r in self.list_recipes(user_id=user_id) if r["id"] == int(recipe_id)),
                None,
            )
            if rec_match and rec_match.get("pairing_mode") in ("bread", "side"):
                resolved_pairing = rec_match.get("default_pairing_key") or ""

        slot_obj: dict[str, Any] = {
            "title": title.strip(),
            "recipe_id": recipe_id,
            "is_recommendation": bool(is_recommendation),
            "custom_ingredients": custom_ingredients or [],
        }
        if resolved_pairing:
            slot_obj["pairing_key"] = resolved_pairing

        days.setdefault(day_norm, {})[meal_norm] = slot_obj
        return self.save_weekly_plan(days=days, week_start=wk, user_id=user_id)

    def set_weekly_meal_slots_manual(
        self,
        day_keys: list[str],
        meal_type: str,
        recipe_id: int | None = None,
        custom_title: str = "",
        clear: bool = False,
        pairing_key: str | None = None,
        week_start: str | None = None,
        user_id: int = 1,
    ) -> dict[str, Any]:
        wk = week_start or current_week_monday()
        plan = self.get_weekly_plan(wk, user_id=user_id)
        days = plan["days"] if plan else {d[0]: {} for d in DAYS_HU}
        valid_day_keys = {d[0] for d in DAYS_HU}
        meal_norm = strip_accents(meal_type.lower().strip())
        if meal_norm not in MEAL_TYPES:
            raise ValueError(f"Ismeretlen étkezés: {meal_type}")

        resolved_title = custom_title.strip()
        default_rec_pairing = ""
        if recipe_id is not None:
            matches = [r for r in self.list_recipes(user_id=user_id) if r["id"] == int(recipe_id)]
            if not matches:
                raise ValueError(f"Nem található recept ezzel az ID-val: {recipe_id}")
            resolved_title = matches[0]["title"]
            if matches[0].get("pairing_mode") in ("bread", "side"):
                default_rec_pairing = matches[0].get("default_pairing_key") or ""

        resolved_pairing = (
            pairing_key.strip() if pairing_key is not None else default_rec_pairing
        )

        for dk in day_keys:
            day_norm = strip_accents(dk.lower().strip())
            if day_norm not in valid_day_keys:
                continue
            day_dict = days.setdefault(day_norm, {})
            if clear:
                day_dict.pop(meal_norm, None)
            else:
                if not resolved_title:
                    raise ValueError("Adj meg egy receptet vagy ételnevet!")
                slot_obj = {
                    "title": resolved_title,
                    "recipe_id": int(recipe_id) if recipe_id is not None else None,
                    "is_recommendation": False,
                    "custom_ingredients": [],
                }
                if resolved_pairing:
                    slot_obj["pairing_key"] = resolved_pairing
                day_dict[meal_norm] = slot_obj
        return self.save_weekly_plan(days=days, week_start=wk, user_id=user_id)

    def set_weekly_meal_slot_pairing(
        self,
        day_keys: list[str],
        meal_type: str,
        pairing_key: str,
        week_start: str | None = None,
        user_id: int = 1,
    ) -> dict[str, Any]:
        """1-kattintásos köret / pékáru csere (vagy eltávolítás üres stringgel) bármelyik betervezett étkezésen."""
        wk = week_start or current_week_monday()
        plan = self.get_weekly_plan(wk, user_id=user_id)
        if not plan:
            raise ValueError("Még nincs heti menü ezen a héten.")
        days = plan["days"]
        valid_day_keys = {d[0] for d in DAYS_HU}
        meal_norm = strip_accents(meal_type.lower().strip())
        if meal_norm not in MEAL_TYPES:
            raise ValueError(f"Ismeretlen étkezés: {meal_type}")
        clean_pkey = (pairing_key or "").strip()
        if clean_pkey and clean_pkey not in self.get_pairings_by_key(user_id=user_id):
            raise ValueError(f"Ismeretlen köret / pékáru: {clean_pkey}")

        for dk in day_keys:
            day_norm = strip_accents(dk.lower().strip())
            if day_norm not in valid_day_keys:
                continue
            slot = days.get(day_norm, {}).get(meal_norm)
            if not slot:
                continue
            if clean_pkey:
                slot["pairing_key"] = clean_pkey
            else:
                slot.pop("pairing_key", None)
        return self.save_weekly_plan(days=days, week_start=wk, user_id=user_id)

    def reset_weekly_plan(self, week_start: str | None = None, user_id: int = 1) -> dict[str, Any]:
        wk = week_start or current_week_monday()
        empty_days = {d[0]: {} for d in DAYS_HU}
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO weekly_plans (user_id, week_start, status, plan_json, adhoc_items_json, recommendation_note, updated_at)
                VALUES (?, ?, 'DRAFT', ?, '[]', '', datetime('now'))
                ON CONFLICT(user_id, week_start) DO UPDATE SET
                    status = 'DRAFT',
                    plan_json = excluded.plan_json,
                    adhoc_items_json = '[]',
                    recommendation_note = '',
                    updated_at = datetime('now')
                """,
                (int(user_id), wk, json.dumps(empty_days, ensure_ascii=False)),
            )
        return self.get_weekly_plan(wk, user_id=user_id) or {}

    def add_adhoc_item_to_week(
        self,
        name: str,
        quantity: float = 1.0,
        unit: str = "db",
        brand_hint: str = "",
        week_start: str | None = None,
        user_id: int = 1,
    ) -> dict[str, Any]:
        wk = week_start or current_week_monday()
        plan = self.get_weekly_plan(wk, user_id=user_id)
        days = plan["days"] if plan else {d[0]: {} for d in DAYS_HU}
        adhoc = list(plan["adhoc_items"]) if plan else []
        adhoc.append(
            {
                "name": name.strip(),
                "quantity": float(quantity),
                "unit": (unit or "db").strip(),
                "brand_hint": (brand_hint or "").strip(),
            }
        )
        return self.save_weekly_plan(days=days, week_start=wk, adhoc_items=adhoc, user_id=user_id)

    def aggregate_shopping_list(
        self, week_start: str | None = None, user_id: int = 1
    ) -> dict[str, Any]:
        wk = week_start or current_week_monday()
        plan = self.get_weekly_plan(wk, user_id=user_id)
        recipes_by_id = {r["id"]: r for r in self.list_recipes(user_id=user_id)}
        pairings_by_key = self.get_pairings_by_key(user_id=user_id)
        staples_keys = {s["key"] for s in self.list_staples(user_id=user_id)}
        prefs_by_key = {p["ingredient_key"]: p for p in self.list_product_preferences(user_id=user_id)}
        planner_prefs = self.get_planner_settings(user_id=user_id)
        active_allergens = planner_prefs.get("allergens") or []

        merged: dict[tuple[str, str], dict[str, Any]] = {}
        staples_needed: set[str] = set()

        # Egész csomagban/üvegben megadott kenhető/ízesítő tételek, amelyek több reggelire/napra elegek
        multi_day_pack_keywords = (
            "vaj",
            "margarin",
            "sajtkr",
            "vajkr",
            "majkr",
            "májkr",
            "lekvar",
            "lekvár",
            "mez",
            "méz",
            "mogyorovaj",
            "mogyoróvaj",
            "ketchup",
            "mustar",
            "mustár",
            "majonez",
            "majonéz",
            "humusz",
            "hummusz",
            "pesto",
            "nutella",
        )
        bread_keywords = ("kenyer", "kenyér", "toast", "kalacs", "kalács")
        pack_units = {"db", "csomag", "cs", "doboz", "uveg", "tubus", "flakon", "pohar"}

        def _canonical_qty_unit(qty: float, unit: str) -> tuple[float, str, str]:
            """Átváltható egységek (g/dkg/kg, ml/dl/l) közös kulcsra hozása."""
            u_clean = (unit or "db").strip()
            uk = normalize_key(u_clean)
            if uk == "kg":
                return round(float(qty) * 1000.0, 2), "g", "kg"
            if uk == "dkg":
                return round(float(qty) * 10.0, 2), "g", "g"
            if uk == "g":
                return round(float(qty), 2), "g", "g"
            if uk == "l":
                return round(float(qty) * 1000.0, 2), "ml", "l"
            if uk == "dl":
                return round(float(qty) * 100.0, 2), "ml", "ml"
            if uk == "ml":
                return round(float(qty), 2), "ml", "ml"
            return round(float(qty), 2), uk or "db", u_clean or "db"

        def _accumulate(
            name: str,
            qty: float,
            unit: str,
            is_staple: bool = False,
            brand_hint: str = "",
            origin: str = "",
        ) -> None:
            nkey = normalize_key(name)
            if is_staple or nkey in staples_keys:
                staples_needed.add(name.strip())
                return
            c_qty, c_unit_key, display_unit = _canonical_qty_unit(qty, unit)
            diet_tags = detect_diet_requirements(name, active_allergens)
            bucket_key = (nkey, c_unit_key)
            if bucket_key not in merged:
                pref = prefs_by_key.get(nkey)
                pref_ok = pref is not None
                if pref and diet_tags:
                    pname_low = pref["kifli_product_name"].lower()
                    if any(dt not in pname_low for dt in diet_tags):
                        pref_ok = False
                search_hint = f"{' '.join(diet_tags)} {name.strip()}".strip() if diet_tags else name.strip()
                merged[bucket_key] = {
                    "name": name.strip(),
                    "quantity": float(c_qty),
                    "unit": c_unit_key,
                    "_prefer_unit": display_unit,
                    "_occurrences": 1,
                    "_per_entry_qtys": [float(c_qty)],
                    "brand_hint": brand_hint.strip(),
                    "diet_tags": diet_tags,
                    "search_hint": search_hint,
                    "preferred_kifli_product": (
                        {
                            "id": pref["kifli_product_id"],
                            "name": pref["kifli_product_name"],
                        }
                        if (pref and pref_ok)
                        else None
                    ),
                    "used_in": [origin] if origin else [],
                }
            else:
                merged[bucket_key]["quantity"] = round(merged[bucket_key]["quantity"] + float(c_qty), 2)
                merged[bucket_key]["_occurrences"] += 1
                merged[bucket_key]["_per_entry_qtys"].append(float(c_qty))
                if display_unit in ("kg", "l"):
                    merged[bucket_key]["_prefer_unit"] = display_unit
                if brand_hint and not merged[bucket_key]["brand_hint"]:
                    merged[bucket_key]["brand_hint"] = brand_hint.strip()
                if origin and origin not in merged[bucket_key]["used_in"]:
                    merged[bucket_key]["used_in"].append(origin)

        if plan:
            household_size = max(1, int(planner_prefs.get("household_size", 2) or 2))
            plan_days_count = max(1, min(7, int(planner_prefs.get("plan_days", 7) or 7)))
            days_per_meal = max(1, min(4, int(planner_prefs.get("days_per_meal", 2) or 2)))
            active_days = DAYS_HU[:plan_days_count]

            # Batch-cooking követés: egymást követő napokon azonos ebéd/vacsora = 1 főzési blokk!
            # (title_key, last_day_idx, remaining_covered_days)
            batch_state: dict[str, tuple[str, int, int]] = {}
            for day_idx, (day_code, day_label) in enumerate(active_days):
                day_slots = plan["days"].get(day_code, {})
                for meal_code in MEAL_TYPES:
                    slot = day_slots.get(meal_code)
                    if not slot:
                        batch_state.pop(meal_code, None)
                        continue
                    rid = slot.get("recipe_id")
                    title_key = str(rid) if rid else normalize_key(slot.get("title", ""))
                    rec_obj = recipes_by_id.get(rid) if rid else None
                    servings = max(1, int(rec_obj["servings"])) if rec_obj else household_size

                    # Ha ebéd vagy vacsora ismétlődik egymást követő napokon, a főétel 1 főzési blokk;
                    # de a mellé választott KÍSÉRŐ (köret / pékáru) minden egyes nap külön számolódik,
                    # így pl. Hétfőn Rántott karaj + Krumplipüré, Kedden Rántott karaj + Jázmin rizs is pontos!
                    skip_main_dish = False
                    if meal_code in ("ebed", "vacsora"):
                        prev = batch_state.get(meal_code)
                        if prev and prev[0] == title_key and prev[1] == day_idx - 1 and prev[2] > 0:
                            batch_state[meal_code] = (title_key, day_idx, prev[2] - 1)
                            skip_main_dish = True
                            qty_scale = 0.0
                        else:
                            # Nézzük meg, a következő napo(ko)n is ugyanez az étel következik-e
                            consecutive_days = 1
                            for look_idx in range(day_idx + 1, len(active_days)):
                                nxt_slot = plan["days"].get(active_days[look_idx][0], {}).get(meal_code)
                                if not nxt_slot:
                                    break
                                nxt_rid = nxt_slot.get("recipe_id")
                                nxt_key = str(nxt_rid) if nxt_rid else normalize_key(nxt_slot.get("title", ""))
                                if nxt_key == title_key:
                                    consecutive_days += 1
                                else:
                                    break

                            if consecutive_days > 1 and (
                                rec_obj is None
                                or servings >= 4
                                or servings >= household_size * 2
                            ):
                                max_batch_span = max(2, days_per_meal, servings // household_size)
                                cover = min(consecutive_days, max_batch_span)
                                batch_state[meal_code] = (title_key, day_idx, cover - 1)
                                if rec_obj and servings < household_size:
                                    qty_scale = round(household_size / servings, 2)
                                else:
                                    qty_scale = 1.0
                            else:
                                batch_state.pop(meal_code, None)
                                if rec_obj and household_size > servings:
                                    qty_scale = round(household_size / servings, 2)
                                else:
                                    qty_scale = 1.0
                    else:
                        batch_state.pop(meal_code, None)
                        qty_scale = round(household_size / servings, 2) if rec_obj else 1.0

                    origin_label = f"{day_label} {meal_code}: {slot.get('title', '')}"
                    if not skip_main_dish:
                        custom_ings = slot.get("custom_ingredients") or []
                        if rec_obj and not custom_ings:
                            for ing in rec_obj["ingredients"]:
                                _accumulate(
                                    ing["name"],
                                    round(float(ing["quantity"]) * qty_scale, 2),
                                    ing["unit"],
                                    bool(ing["is_staple"]),
                                    ing.get("brand_hint", ""),
                                    origin_label,
                                )
                        else:
                            for ing in custom_ings:
                                _accumulate(
                                    str(ing.get("name", "")),
                                    float(ing.get("quantity", 1) or 1),
                                    str(ing.get("unit", "db") or "db"),
                                    bool(ing.get("is_staple", False)),
                                    str(ing.get("brand_hint", "") or ""),
                                    origin_label,
                                )

                    # Kísérő (köret / pékáru) hozzávalók hozzáadása az adott napra (household_size főre!)
                    slot_pkey = slot.get("pairing_key")
                    if slot_pkey is None and rec_obj and rec_obj.get("pairing_mode") in ("bread", "side"):
                        slot_pkey = rec_obj.get("default_pairing_key") or ""
                    if slot_pkey and slot_pkey in pairings_by_key:
                        p_obj = pairings_by_key[slot_pkey]
                        p_origin = f"{day_label} {meal_code} kísérő: {p_obj['title']}"
                        for p_ing in p_obj.get("ingredients", []):
                            _accumulate(
                                str(p_ing["name"]),
                                round(float(p_ing.get("quantity", 1) or 1) * household_size, 2),
                                str(p_ing.get("unit", "g") or "g"),
                                bool(p_ing.get("is_staple", False)),
                                str(p_ing.get("brand_hint", "") or ""),
                                p_origin,
                            )

            for adhoc in plan.get("adhoc_items", []):
                _accumulate(
                    adhoc["name"],
                    adhoc["quantity"],
                    adhoc["unit"],
                    False,
                    adhoc.get("brand_hint", ""),
                    "Chatben kért extra",
                )

            # Heti józan ész / csomag-optimalizálás:
            # 1) Ha egy szendvics/reggeli receptben egész vekni kenyér (pl. 0.5-1 db vagy >=400 g/alkalom)
            #    szerepel több napon át, ne szorozza fel 7 veknire (3.5-7 kg kenyérre)!
            # 2) Ha egész csomag/doboz kenhető (vaj, sajtkrém, lekvár...) szerepel több napon át,
            #    ne rendeljen 7 doboz vajat egy hétre!
            import math

            for entry in merged.values():
                nkey = normalize_key(entry["name"])
                occ = int(entry.pop("_occurrences", 1))
                per_qtys: list[float] = entry.pop("_per_entry_qtys", [entry["quantity"]])
                prefer_unit = entry.pop("_prefer_unit", entry["unit"])

                if occ >= 2:
                    avg_entry_qty = sum(per_qtys) / len(per_qtys)
                    is_bread = any(bk in nkey for bk in bread_keywords)
                    is_pack_spread = any(pk in nkey for pk in multi_day_pack_keywords)

                    if is_bread:
                        if entry["unit"] == "g" and avg_entry_qty >= 350.0:
                            # Reális heti fogyasztás: ~100 g / fő / alkalom (de min. 1 vekni = 500 g)
                            realistic_g = max(500.0, round(occ * household_size * 100.0, 0))
                            if entry["quantity"] > realistic_g:
                                entry["quantity"] = realistic_g
                                entry["note"] = f"Heti összevonás ({occ} étkezésre optimalizálva, nem {occ}× vekni)"
                        elif entry["unit"] in ("db", "csomag") and avg_entry_qty >= 0.45:
                            # 1 vekni kenyér (~500-750g) 2 főnek kb. 3 étkezésre elég
                            servings_per_loaf = max(1, round(6 / max(1, household_size)))
                            realistic_loaves = float(max(1, math.ceil(occ / servings_per_loaf)))
                            if entry["quantity"] > realistic_loaves:
                                entry["quantity"] = realistic_loaves
                                entry["note"] = f"Heti összevonás ({occ} étkezésre {int(realistic_loaves)} vekni)"
                    elif is_pack_spread and entry["unit"] in pack_units and avg_entry_qty >= 0.5:
                        realistic_packs = float(max(1, math.ceil(occ / 4)))
                        if entry["quantity"] > realistic_packs:
                            entry["quantity"] = realistic_packs
                            entry["note"] = f"Heti összevonás ({occ} étkezésre {int(realistic_packs)} csomag elég)"

                # Szép mértékegység-visszaalakítás (g -> kg, ml -> l ha >= 1000 vagy eredetileg kg/l volt)
                if entry["unit"] == "g" and (prefer_unit == "kg" or entry["quantity"] >= 1000.0):
                    entry["quantity"] = round(entry["quantity"] / 1000.0, 2)
                    entry["unit"] = "kg"
                elif entry["unit"] == "ml" and (prefer_unit == "l" or entry["quantity"] >= 1000.0):
                    entry["quantity"] = round(entry["quantity"] / 1000.0, 2)
                    entry["unit"] = "l"
                elif prefer_unit and entry["unit"] not in ("g", "ml", "kg", "l"):
                    entry["unit"] = prefer_unit
        else:
            for entry in merged.values():
                entry.pop("_occurrences", None)
                entry.pop("_per_entry_qtys", None)
                entry.pop("_prefer_unit", None)

        pending_general = [
            item
            for item in self.list_general_items(include_ordered=False, user_id=user_id)
            if item["status"] == "PENDING"
        ]
        in_cart_general = [
            item
            for item in self.list_general_items(include_ordered=False, user_id=user_id)
            if item["status"] == "IN_CART"
        ]

        return {
            "week_start": wk,
            "recipe_and_adhoc_items": list(merged.values()),
            "general_pending_items": [
                {
                    "general_item_id": g["id"],
                    "name": g["name"],
                    "quantity": g["quantity"],
                    "unit": g["unit"],
                    "brand_hint": g["brand_hint"],
                    "preferred_kifli_product": (
                        {
                            "id": prefs_by_key[normalize_key(g["name"])]["kifli_product_id"],
                            "name": prefs_by_key[normalize_key(g["name"])]["kifli_product_name"],
                        }
                        if normalize_key(g["name"]) in prefs_by_key
                        else None
                    ),
                }
                for g in pending_general
            ],
            "general_already_in_cart": in_cart_general,
            "staples_assumed_at_home": sorted(staples_needed),
        }

    # -------------------------------------------------------------------------
    # Chat napló
    # -------------------------------------------------------------------------
    def add_chat_message(
        self, role: str, content: str, source: str = "web", user_id: int = 1
    ) -> None:
        with self.connect() as conn:
            conn.execute(
                "INSERT INTO chat_messages (user_id, role, source, content) VALUES (?, ?, ?, ?)",
                (int(user_id), role, source, content),
            )

    def get_recent_chat_messages(self, limit: int = 16, user_id: int = 1) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, role, source, content, created_at FROM chat_messages WHERE user_id = ? ORDER BY id DESC LIMIT ?",
                (int(user_id), limit),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    def clear_chat_history(self, user_id: int = 1) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM chat_messages WHERE user_id = ?", (int(user_id),))

    # -------------------------------------------------------------------------
    # Tervező preferenciák
    # -------------------------------------------------------------------------
    def get_planner_settings(self, user_id: int = 1) -> dict[str, Any]:
        result = dict(self.DEFAULT_PLANNER_SETTINGS)
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT key, value_json FROM planner_settings WHERE user_id = ?",
                (int(user_id),),
            ).fetchall()
            for r in rows:
                if r["key"] in result:
                    try:
                        result[r["key"]] = json.loads(r["value_json"])
                    except Exception:
                        pass
        return result

    def update_planner_settings(
        self, updates: dict[str, Any], user_id: int = 1
    ) -> dict[str, Any]:
        current = self.get_planner_settings(user_id=user_id)
        with self.connect() as conn:
            for k, v in updates.items():
                if k not in self.DEFAULT_PLANNER_SETTINGS or v is None:
                    continue
                if k == "weekly_budget_ft":
                    v = max(0, int(v))
                elif k == "daily_calorie_target":
                    raw_cal = int(v)
                    v = 0 if raw_cal <= 0 else max(800, min(6000, raw_cal))
                elif k == "household_size":
                    v = max(1, min(12, int(v)))
                elif k == "plan_days":
                    v = max(1, min(7, int(v)))
                elif k == "days_per_meal":
                    v = max(1, min(4, int(v)))
                elif k == "min_healthy_score":
                    v = max(1.0, min(5.0, round(float(v), 1)))
                elif k == "ai_recommendation_count":
                    v = max(1, min(7, int(v)))
                elif k in (
                    "prefer_private_label",
                    "prefer_discounts_and_save_food",
                    "ai_recommendations_enabled",
                ):
                    v = bool(v)
                elif k == "allergens":
                    v = [str(a).strip().lower() for a in v if str(a).strip()]
                elif k == "ai_recommendation_meals":
                    cleaned = [
                        strip_accents(str(m).strip().lower())
                        for m in v
                        if strip_accents(str(m).strip().lower()) in MEAL_TYPES
                    ]
                    v = cleaned or ["ebed"]
                elif k == "recipe_sources":
                    valid_sources = ("own", "community", "kifli")
                    cleaned = [
                        str(s).strip().lower()
                        for s in v
                        if str(s).strip().lower() in valid_sources
                    ]
                    v = list(dict.fromkeys(cleaned)) or ["own"]
                current[k] = v
                conn.execute(
                    """
                    INSERT INTO planner_settings (user_id, key, value_json, updated_at)
                    VALUES (?, ?, ?, datetime('now'))
                    ON CONFLICT(user_id, key) DO UPDATE SET
                        value_json = excluded.value_json,
                        updated_at = datetime('now')
                    """,
                    (int(user_id), k, json.dumps(v, ensure_ascii=False)),
                )
        return current

    # -------------------------------------------------------------------------
    # Páros Kaja Tinder Match
    # -------------------------------------------------------------------------
    def create_tinder_session(
        self,
        meal_type: str = "ebed",
        target_days: list[str] | None = None,
        owner_user_id: int = 1,
    ) -> dict[str, Any]:
        meal_norm = strip_accents(meal_type.lower().strip())
        if meal_norm not in MEAL_TYPES:
            meal_norm = "ebed"
        days = target_days or ["hetfo", "kedd"]
        alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
        code = "".join(secrets.choice(alphabet) for _ in range(4))
        with self.connect() as conn:
            conn.execute(
                """
                INSERT INTO tinder_sessions (code, owner_user_id, meal_type, target_days_json)
                VALUES (?, ?, ?, ?)
                """,
                (code, int(owner_user_id), meal_norm, json.dumps(days, ensure_ascii=False)),
            )
        return self.get_tinder_session(code)

    def get_tinder_session(self, code: str) -> dict[str, Any]:
        clean_code = code.strip().upper()
        with self.connect() as conn:
            sess = conn.execute(
                "SELECT * FROM tinder_sessions WHERE code = ?", (clean_code,)
            ).fetchone()
            if not sess:
                raise ValueError(f"Nem található Páros Tinder szoba ezzel a kóddal: {clean_code}")
            swipes = conn.execute(
                "SELECT user_slot, recipe_id, decision, swiped_at FROM tinder_swipes WHERE session_code = ?",
                (clean_code,),
            ).fetchall()

        owner_uid = int(sess["owner_user_id"])
        meal_type = str(sess["meal_type"] or "ebed")
        p1_likes: set[int] = set()
        p2_likes: set[int] = set()
        p1_swiped: list[int] = []
        p2_swiped: list[int] = []
        for s in swipes:
            rid = int(s["recipe_id"])
            if s["user_slot"] == "p1":
                p1_swiped.append(rid)
                if s["decision"] == "like":
                    p1_likes.add(rid)
            else:
                p2_swiped.append(rid)
                if s["decision"] == "like":
                    p2_likes.add(rid)

        owner_recipes = self.list_recipes(user_id=owner_uid)
        deck_recipes = [r for r in owner_recipes if meal_type in r["categories"]]
        if not deck_recipes:
            deck_recipes = owner_recipes

        matched_ids = sorted(p1_likes.intersection(p2_likes))
        recipes_by_id = {r["id"]: r for r in owner_recipes}
        matched_recipes = [recipes_by_id[rid] for rid in matched_ids if rid in recipes_by_id]
        accepted_matches = json.loads(sess["accepted_matches_json"] or "[]")

        return {
            "code": sess["code"],
            "owner_user_id": owner_uid,
            "meal_type": meal_type,
            "target_days": json.loads(sess["target_days_json"]),
            "accepted_matches": accepted_matches,
            "is_completed": bool(sess["is_completed"]),
            "created_at": sess["created_at"],
            "p1_swiped_ids": p1_swiped,
            "p2_swiped_ids": p2_swiped,
            "p1_like_count": len(p1_likes),
            "p2_like_count": len(p2_likes),
            "deck_recipes": deck_recipes,
            "matches": matched_recipes,
        }

    def update_tinder_session_days(self, code: str, target_days: list[str]) -> dict[str, Any]:
        clean_code = code.strip().upper()
        valid_days = [d[0] for d in DAYS_HU]
        days = [d for d in target_days if d in valid_days] or ["hetfo"]
        with self.connect() as conn:
            cur = conn.execute(
                "UPDATE tinder_sessions SET target_days_json = ?, is_completed = 0 WHERE code = ?",
                (json.dumps(days, ensure_ascii=False), clean_code),
            )
            if cur.rowcount == 0:
                raise ValueError(f"Nem található közös szoba ezzel a kóddal: {clean_code}")
        return self.get_tinder_session(clean_code)

    def accept_tinder_match(
        self,
        code: str,
        recipe_id: int,
        meal_type: str,
        requested_days: list[str] | None,
        actor_user_id: int,
    ) -> dict[str, Any]:
        clean_code = code.strip().upper()
        valid_days = [d[0] for d in DAYS_HU]
        sess = self.get_tinder_session(clean_code)
        owner_uid = int(sess["owner_user_id"])
        accepted_list: list[dict[str, Any]] = list(sess.get("accepted_matches") or [])

        # Idempotens: ha a másik telefon már elfogadta ezt a receptet, ne írjuk felül más napra!
        existing = next((a for a in accepted_list if int(a["recipe_id"]) == int(recipe_id)), None)
        if existing:
            return {
                "already_accepted": True,
                "placed_days": existing["days"],
                "session": sess,
                "plan": self.get_weekly_plan(user_id=owner_uid),
                "aggregated_shopping": self.aggregate_shopping_list(user_id=owner_uid),
            }

        # Szerver-oldali hiteles naplista (a szoba target_days mezője az igazság forrása!)
        use_days = [d for d in (sess.get("target_days") or []) if d in valid_days]
        if not use_days and requested_days:
            use_days = [d for d in requested_days if d in valid_days]
        if not use_days:
            use_days = ["hetfo"]

        meal_norm = strip_accents((meal_type or sess["meal_type"] or "ebed").lower().strip())
        if meal_norm not in MEAL_TYPES:
            meal_norm = "ebed"

        updated_owner_plan = self.set_weekly_meal_slots_manual(
            day_keys=use_days,
            meal_type=meal_norm,
            recipe_id=int(recipe_id),
            user_id=owner_uid,
        )

        rec = next(
            (r for r in sess.get("deck_recipes", []) if int(r["id"]) == int(recipe_id)),
            None,
        )
        rec_title = rec["title"] if rec else f"Recept #{recipe_id}"

        # Ha a 2. fél még külön fiókkal játszik (nincs háztartásba kapcsolva), pontosan UGYANAZOKRA a napokra kerüljön be neki is!
        if int(actor_user_id) != owner_uid:
            self.set_weekly_meal_slots_manual(
                day_keys=use_days,
                meal_type=meal_norm,
                custom_title=rec_title,
                user_id=int(actor_user_id),
            )

        # Léptessük előre a szoba napjait a szerveren, hogy mindkét telefon ugyanarra a következő napra ugorjon!
        planner = self.get_planner_settings(user_id=owner_uid)
        plan_days = max(1, min(7, int(planner.get("plan_days", 7))))
        avail = valid_days[:plan_days]
        indices = [avail.index(d) for d in use_days if d in avail]
        max_idx = max(indices) if indices else 0
        span = max(1, len(use_days))

        is_completed = (max_idx + 1) >= len(avail) or len(use_days) >= len(avail)
        if is_completed:
            next_days = avail[: min(span, len(avail))]
        else:
            next_start = max_idx + 1
            next_days = avail[next_start : next_start + span] or [avail[0]]

        accepted_list.append(
            {
                "recipe_id": int(recipe_id),
                "title": rec_title,
                "days": use_days,
                "meal_type": meal_norm,
            }
        )
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE tinder_sessions
                SET target_days_json = ?, accepted_matches_json = ?, is_completed = ?
                WHERE code = ?
                """,
                (
                    json.dumps(next_days, ensure_ascii=False),
                    json.dumps(accepted_list, ensure_ascii=False),
                    1 if is_completed else 0,
                    clean_code,
                ),
            )

        fresh_session = self.get_tinder_session(clean_code)
        return {
            "already_accepted": False,
            "placed_days": use_days,
            "is_completed": is_completed,
            "session": fresh_session,
            "plan": updated_owner_plan,
            "aggregated_shopping": self.aggregate_shopping_list(user_id=owner_uid),
        }

    def record_tinder_swipe(
        self, code: str, user_slot: str, recipe_id: int, decision: str
    ) -> dict[str, Any]:
        clean_code = code.strip().upper()
        slot = "p1" if user_slot.strip().lower() == "p1" else "p2"
        dec = "like" if decision.strip().lower() == "like" else "pass"

        with self.connect() as conn:
            sess = conn.execute(
                "SELECT code FROM tinder_sessions WHERE code = ?", (clean_code,)
            ).fetchone()
            if not sess:
                raise ValueError(f"Nem található Páros Tinder szoba: {clean_code}")
            conn.execute(
                """
                INSERT INTO tinder_swipes (session_code, user_slot, recipe_id, decision, swiped_at)
                VALUES (?, ?, ?, ?, datetime('now'))
                ON CONFLICT(session_code, user_slot, recipe_id) DO UPDATE SET
                    decision = excluded.decision,
                    swiped_at = datetime('now')
                """,
                (clean_code, slot, int(recipe_id), dec),
            )

        state = self.get_tinder_session(clean_code)
        is_match = dec == "like" and any(m["id"] == int(recipe_id) for m in state["matches"])
        matched_recipe = (
            next((m for m in state["matches"] if m["id"] == int(recipe_id)), None)
            if is_match
            else None
        )
        return {
            "is_match": is_match,
            "matched_recipe": matched_recipe,
            "session": state,
        }
