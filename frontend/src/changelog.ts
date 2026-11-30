export type ReleaseTag = "new" | "fix" | "perf";

export interface ReleaseChange {
  tag: ReleaseTag;
  title: string;
  detail: string;
}

export interface ReleaseEntry {
  version: string;
  date: string;
  headline: string;
  changes: ReleaseChange[];
}

export const APP_VERSION = "v2.6.0";

export const RELEASE_NOTES: ReleaseEntry[] = [
  {
    version: "v2.6.0",
    date: "2026-11-30",
    headline: "1-érintéses cserélhető Köret & Pékáru kísérők (duplikált receptek nélkül!)",
    changes: [
      {
        tag: "new",
        title: "Cserélhető Pékáru & Köret pirula a Heti menüben",
        detail:
          "Elég egyszer felvenni pl. a Virslit vagy a Rántott karajt: a menükártyán 1 érintéssel átválthatod a kísérőjét (pl. Vadkovászos kenyér ↔ Puffasztott rizs, Krumplipüré ↔ Jázmin rizs / Bulgur / Saláta).",
      },
      {
        tag: "new",
        title: "Beépített + saját bővíthető Köretek & Pékáruk tár (Kamra fül)",
        detail:
          "14 előre beállított kísérő pontos Kifli-alapanyagokkal és makrókkal, amit saját tételekkel (pl. Kuszkusz, Abonett) is szabadon bővíthetsz.",
      },
      {
        tag: "perf",
        title: "Automatikus bevásárlólista & napi kalória szinkron",
        detail:
          "2 napos főtt ételnél a főétel 1 főzés marad, miközben a két napra választott két különböző köretet külön-külön pontosan kiszámolja (0 AI tokennel).",
      },
    ],
  },
  {
    version: "v2.5.0",
    date: "2026-11-30",
    headline: "Villámgyors Kifli kosárépítő, okos heti mennyiségek & AI Új menü választó",
    changes: [
      {
        tag: "perf",
        title: "Villámgyors, 100%-os Kifli.hu kosárépítés",
        detail:
          "A lassú chat-hurok helyett párhuzamos Kifli-keresés + 1-körös AI kiválasztás és automatikus fallback építi a kosarat (~5–8 mp, egyetlen alapanyag sem marad ki).",
      },
      {
        tag: "fix",
        title: "Okos heti bevásárlólista-összevonás (kenyér, vaj, többnapos főzés)",
        detail:
          "7 napos szendvicsnél nem rendel 3,5–7 kg kenyeret vagy 7 db vajat; 2 napos főtt ételnél (pl. leves) 1 főzéssel számol, és összevonja a g/kg valamint ml/l egységeket.",
      },
      {
        tag: "new",
        title: "AI Új menü választó popup",
        detail:
          "Ha már vannak ételek a héten, rákérdez: Teljes újratervezés (tiszta lappal) vagy Csak az üres helyek feltöltése.",
      },
      {
        tag: "new",
        title: "Beépített Release Notes (Újdonságok)",
        detail:
          "Minden kiadás újdonságai és javításai közvetlenül az appból követhetők.",
      },
    ],
  },
  {
    version: "v2.4.0",
    date: "2026-11-26",
    headline: "Anthropic Claude API támogatás, receptkereső & Kifli.hu útmutató",
    changes: [
      {
        tag: "new",
        title: "Anthropic Claude API (BYOK) támogatás",
        detail:
          "A Beállítások alatt a Gemini és OpenAI mellett már saját Claude API kulccsal (Haiku 4.5 / Sonnet 4) is futtatható a Séf AI.",
      },
      {
        tag: "new",
        title: "Receptkereső, szűrők és rendezés",
        detail:
          "A Saját receptjeim fülön névre és hozzávalóra is kereshetsz, szűrhetsz étkezésre, Fitt (4–5) pontszámra, Privát/Nyilvános állapotra, és rendezhetsz A→Z / kcal / egészség szerint.",
      },
      {
        tag: "new",
        title: "Lépésről lépésre Kifli.hu összekapcsolási útmutató",
        detail:
          "Közérthető felugró ablak magyarázza el, miért kell a localhost linket bemásolni az egyszeri belépés végén.",
      },
      {
        tag: "perf",
        title: "GZip tömörítés és ~50%-kal kisebb AI token-fogyasztás",
        detail:
          "Gyorsabb mobilos betöltés és kompaktabb recept-kontextus az AI menütervező számára.",
      },
    ],
  },
  {
    version: "v2.3.0",
    date: "2026-11-25",
    headline: "Családi fiók, Recept válogatás, ±10% kalóriacél & Közös Menüválasztó szinkron",
    changes: [
      {
        tag: "new",
        title: "Családi / Háztartási fiók összekapcsolása",
        detail:
          "6 karakteres meghívókóddal közös Kifli.hu fiókot, kosarat, receptkönyvet, kamrát, heti menüt és AI kulcsot használhat a család.",
      },
      {
        tag: "new",
        title: "Recept válogatás (Kifli.hu + Közösség + Nyilvános/Privát)",
        detail:
          "Bármelyik recept megosztható nyilvánosan, a Recept válogatásból pedig 0 AI tokennel menthetsz el Kifli.hu és közösségi recepteket. A Beállításokban megadható, mely forrásokból tervezzen az AI.",
      },
      {
        tag: "new",
        title: "Napi kalóriacél (±10%) és makró-összesítés",
        detail:
          "Adagonkénti kcal/P/CH/Zs becslés, beállítható napi kalóriacél az AI tervezőhöz, és zöld/piros visszajelzés minden napnál.",
      },
      {
        tag: "fix",
        title: "Közös Menüválasztó szerver-szinkron és automatikus kilépés",
        detail:
          "Mindkét telefonon pontosan ugyanazokra a napokra kerülnek be a közös kedvencek, a hét végén pedig automatikusan visszalép a menühöz.",
      },
    ],
  },
  {
    version: "v2.2.0",
    date: "2026-11-20",
    headline: "Többfelhasználós SaaS, Google belépés, Demo mód & Dedikált Kamra",
    changes: [
      {
        tag: "new",
        title: "Google OAuth belépés & 1-kattintásos Demo fiók",
        detail:
          "Elkülönített felhasználói fiókok, AES-titkosított saját API kulcsok, személyes Claude MCP linkek és regisztráció nélkül kipróbálható szimulált Demo kosár.",
      },
      {
        tag: "new",
        title: "Egységes Beállítások & külön Kamra menü",
        detail:
          "Állítható háztartás-méret (fő), tervezett napok száma, hány napra főzöl 1 ételt, és külön áttekinthető Kamra oldal.",
      },
    ],
  },
  {
    version: "v2.1.0",
    date: "2026-11-15",
    headline: "Sajátmárka-optimalizáló, Smart Restock & Valódi allergén-helyettesítés",
    changes: [
      {
        tag: "new",
        title: "1-kattintásos Kifli Sajátmárka spórolás + Kedvenc-védelem",
        detail:
          "Helyben lecseréli a nem-kedvenc tételeket olcsóbb Kifli sajátmárkásra (Miil, Moddia, Yutto, Kitchin), a kedvenceknél pedig összehasonlító táblázatot mutat.",
      },
      {
        tag: "new",
        title: "Valódi laktóz- és gluténmentes helyettesítés + Smart Restock",
        detail:
          "Mentes termékek automatikus keresése, valamint 0-tokenes fogyási ciklus előrejelzés a Kifli rendelési előzményekből.",
      },
    ],
  },
];
