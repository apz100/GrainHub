import type {
  CalibrationObservation,
  CommodityNamingSource,
  RailReceiptSignal,
  TerminalCapacity,
} from "./graintracker";

// Terminal registry snapshot carried into the web app from the Dec 12
// geofence registry, with the previously missing capacities researched and
// cited Dec 17, 2026. Bushels are stored as bushels: storage volume is not
// converted to tonnes without a named commodity and test-weight assumption.
// A null capacity means no defensible current figure was found, not zero.
const existing = (
  company: string,
  port: string,
  capacity: number,
  status: TerminalCapacity["status"] = "operating",
  capacityNote?: string,
): TerminalCapacity => ({
  company,
  port,
  capacity,
  unit: "metric_tonnes",
  status,
  sourceLabel: "GrainTracker terminal registry, Dec 12, 2026 snapshot",
  sourceUrl: null,
  capacityNote,
});

export const TERMINAL_CAPACITIES: TerminalCapacity[] = [
  existing("Bunge Pool A & B", "Thunder Bay", 362_650),
  existing("Richardson Main", "Thunder Bay", 231_030),
  existing("Richardson Current River", "Thunder Bay", 210_030),
  existing("Superior Elevator ULC", "Thunder Bay", 176_020),
  existing("G3 Mission", "Thunder Bay", 137_740),
  existing("Parrish & Heimbecker", "Goderich", 105_000),
  existing("Cargill", "Sarnia", 151_000),
  existing("ADM Agri-Industries", "Windsor", 134_010),
  existing("G3", "Hamilton", 50_800),
  existing("Parrish & Heimbecker", "Hamilton", 49_500),
  existing("Richardson", "Hamilton", 44_300),
  existing("London Agricultural Commodities", "Port Colborne", 62_500),
  existing("QSL Canada", "Oshawa", 20_000),
  existing("Parrish & Heimbecker (Picton Terminals)", "Picton", 34_400),
  existing(
    "Parrish & Heimbecker / Great Lakes Elevator",
    "Owen Sound",
    106_420,
    "closed",
    "Registry recorded permanent closure Dec 18, 2026; excluded from operating shares.",
  ),
  {
    company: "ADM Milling Midland Elevator",
    port: "Midland",
    capacity: null,
    unit: null,
    status: "operating",
    sourceLabel: "CGC historical licensed capacity, crop year 1992–93",
    sourceUrl: "https://dn721808.ca.archive.org/0/items/P010670-39/P010670-39.pdf",
    capacityNote:
      "Historical capacity was 74,210 metric tonnes. No current official figure found, so current capacity is left blank rather than presenting 1992–93 as current.",
  },
  existing("Port of Johnstown", "Johnstown", 213_120),
  existing("Bunge Canada", "Montreal", 262_000),
  existing("Richardson International (Quebec)", "Sorel-Tracy", 146_460),
  existing("G3 Canada", "Quebec City", 224_030),
  existing("Parrish & Heimbecker (with QSL)", "Quebec City", 97_500),
  existing("Cargill", "Baie-Comeau", 441_780),
  existing(
    "Louis Dreyfus Les Silos Port-Cartier",
    "Port-Cartier",
    292_950,
    "inactive",
    "Licence surrendered Feb 2025 in the registry snapshot.",
  ),
  existing(
    "G3",
    "Trois-Rivieres",
    109_000,
    "not_operating",
    "Rebuild recorded in the registry snapshot; excluded from operating shares.",
  ),
  {
    company: "CHS Inc",
    port: "Duluth-Superior",
    capacity: 18_500_000,
    unit: "bushels",
    status: "closed",
    sourceLabel: "World Grain / Sosland 2025 Grain & Milling Annual",
    sourceUrl: "https://www.world-grain.com/articles/21615-report-chs-to-close-wisconsin-grain-elevator",
    capacityNote: "Permanently closed Aug 31, 2025; excluded from operating shares.",
  },
  {
    company: "Gavilon Grain (Viterra)",
    port: "Duluth-Superior",
    capacity: 9_930_000,
    unit: "bushels",
    status: "operating",
    sourceLabel: "World Grain / Sosland 2025 annual",
    sourceUrl: "https://www.world-grain.com/articles/20739-explosion-damages-viterra-elevator",
    capacityNote:
      "8.7M bu upright + 1.23M bu flat. November 2024 explosion damage means presently usable capacity needs verification.",
  },
  {
    company: "General Mills Elevators S & X",
    port: "Duluth-Superior",
    capacity: 12_700_000,
    unit: "bushels",
    status: "operating",
    sourceLabel: "BNSF Port of Duluth terminal profile",
    sourceUrl: "https://m.bnsf.com/ship-with-bnsf/rail-development/pdf/port-of-duluth.pdf",
    capacityNote:
      "Conservative published physical capacity. Other sources list 13.573M–13.6M bu and about 37% idled in 2026, so usable capacity may be lower.",
  },
  {
    company: "Redwood Group Superior Grain (Daisy & Elevator M)",
    port: "Duluth-Superior",
    capacity: 3_750_000,
    unit: "bushels",
    status: "operating",
    sourceLabel: "Duluth North Star Port, Winter 2026",
    sourceUrl: "https://read.uberflip.com/i/1543157-duluth-north-star-port-winter-2026/14",
    capacityNote:
      "Daisy 1.5M bu + Elevator M 2.25M bu. Redwood acquired the former Hansen-Mueller complex Jan 8, 2026; CME regularity is separate.",
  },
  {
    company: "Hansen-Mueller Elevator A",
    port: "Duluth-Superior",
    capacity: 3_500_000,
    unit: "bushels",
    status: "unverified",
    sourceLabel: "Duluth Seaway Port Authority",
    sourceUrl: "https://duluthport.com/news/hansen-mueller-company-purchases-duluths-elevator-a/",
    capacityNote:
      "Bankruptcy-affected in 2026; excluded from operating capacity shares until normal operating status is verified.",
  },
  {
    company: "Ceres Global / Riverland Ag",
    port: "Duluth-Superior",
    capacity: 12_200_000,
    unit: "bushels",
    status: "operating",
    sourceLabel: "Duluth Seaway Port Authority",
    sourceUrl: "https://duluthport.com/news/no-foolin-m-v-barbro-g-arrives-as-seasons-first-saltie/",
    capacityNote: "CME maximum/regularity figure is 12,158,000 bu, kept separate from rounded physical capacity.",
  },
  existing("The DeLong Co", "Milwaukee", 45_000),
  existing(
    "Illinois Intl Port District elevators",
    "Chicago",
    493_000,
    "unverified",
    "Operator unverified in the registry snapshot; excluded from operating shares.",
  ),
  {
    company: "Louis Dreyfus Company (former Cargill terminal)",
    port: "Burns Harbor",
    capacity: 7_200_000,
    unit: "bushels",
    status: "operating",
    sourceLabel: "Ports of Indiana / Louis Dreyfus Company",
    sourceUrl:
      "https://www.portsofindiana.com/2025/06/23/ports-of-indiana-selects-louis-dreyfus-company-to-reopen-international-agriculture-terminal-at-burns-harbor-port/",
    capacityNote: "Cargill closed the terminal in 2023; LDC reopened it Sep 30, 2026.",
  },
  {
    company: "ADM Grain",
    port: "Toledo",
    capacity: 9_795_000,
    unit: "bushels",
    status: "operating",
    sourceLabel: "CME deliverable-supply filing, 2024",
    sourceUrl: "http://cmegroup.com/content/dam/cmegroup/market-regulation/rule-filings/2024/9/24-231_1.pdf",
  },
  {
    company: "The Andersons Edwin Drive",
    port: "Toledo",
    capacity: 6_732_000,
    unit: "bushels",
    status: "operating",
    sourceLabel: "World Grain / Sosland 2019 annual",
    sourceUrl: "https://www.world-grain.com/articles/12356-grain-entrapment-victims-identified",
    capacityNote:
      "Physical capacity. CME wheat regularity was 5.9M bu in July 2026, with an application to raise it; regularity is not physical capacity.",
  },
  {
    company: "The Andersons River / Kuhlman",
    port: "Toledo",
    capacity: null,
    unit: null,
    status: "operating",
    sourceLabel: "World Grain and CME capacity notices",
    sourceUrl: "https://www.world-grain.com/articles/20958-massive-grain-storage-bin-collapses",
    capacityNote:
      "Historical physical capacity was 7.2M bu before a Jan 2025 tank collapse. Current usable physical capacity is not established; CME regularity fell to 1.57M bu in Dec 2025 and later applications are not proof of restored physical capacity.",
  },
  {
    company: "Midwest Terminals",
    port: "Toledo",
    capacity: null,
    unit: null,
    status: "operating",
    sourceLabel: "Midwest Terminals facility pages",
    sourceUrl: "https://midwestterminals.com/midwest-terminals-south/",
    capacityNote:
      "General/bulk terminal. No dedicated grain-bushel capacity published; storage area is not converted to bushels.",
  },
  {
    company: "General Mills Frontier Elevator",
    port: "Buffalo",
    capacity: 4_588_100,
    unit: "bushels",
    status: "operating",
    sourceLabel: "Preservation Ready Sites Buffalo grain elevators table",
    sourceUrl: "https://www.preservationready.org/Buildings/GrainElevators",
    capacityNote:
      "Nameplate/historic capacity. Other published figures range from 4.0M to 4.75M bu depending on date and usable-storage definition.",
  },
  {
    company: "ADM Standard Elevator",
    port: "Buffalo",
    capacity: 5_000_000,
    unit: "bushels",
    status: "operating",
    sourceLabel: "Preservation Ready Sites, 25 Buffalo River",
    sourceUrl: "https://www.preservationready.org/Buildings/25BuffaloRiver",
    capacityNote: "Main elevator 3M bu + annex 2M bu.",
  },
];

export const COMMODITY_NAMING_SOURCES: CommodityNamingSource[] = [
  {
    name: "BoatNerd Noteworthy Passages",
    url: "https://www.boatnerd.com/category/noteworthy-passages/",
    cadence: "Daily, usually the following day",
    fields: "Vessel, port, dock/company, loading/unloading, destination, and commodity when known",
    limitation:
      "Best public naming source, but volunteer coverage is incomplete and “loading grain” does not identify the grain. Extract facts with attribution; seek permission for systematic commercial reuse.",
  },
  {
    name: "Port of Montreal vessel schedule",
    url: "https://www.port-montreal.com/en/goods/real-time/vessel-schedule",
    cadence: "Per vessel call; poll several times daily",
    fields: "Arrival/departure, status, vessel, berth/operator and agent",
    limitation: "No commodity, tonnes or load/unload field. A grain berth proves a terminal call, not the grain.",
  },
  {
    name: "Port of Quebec ship schedule",
    url: "https://www.portquebec.ca/en/business-and-operations/ship-schedule/",
    cadence: "Per vessel call; poll several times daily",
    fields: "Berth, vessel, timing, length/tonnage, agent, last/next port and broad activity",
    limitation: "“Dry bulk” is not grain and no specific commodity or tonnes are published.",
  },
  {
    name: "Seaway Vessel Transit Information",
    url: "https://www.seaway-greatlakes.com/vessel-transit",
    cadence: "Per transit, several times daily in season",
    fields: "Vessel, direction, last/next location, ETA and lock order",
    limitation: "No cargo, commodity, loaded status or tonnes. Cargo declarations are not published vessel by vessel.",
  },
  {
    name: "CGC Grain Statistics Weekly",
    url: "https://www.canada.ca/en/grain-commission/services/statistics/grain-statistics-weekly.html",
    cadence: "Weekly",
    fields: "Terminal receipts, shipments, exports and stocks by commodity and region/position",
    limitation: "Aggregated weekly context only; it cannot name a vessel or split receipts by company.",
  },
  {
    name: "Company, terminal and port releases",
    url: "https://www.canada.ca/en/grain-commission.html",
    cadence: "Per event",
    fields: "Terminal, vessel, commodity, tonnes or shipment milestone when published",
    limitation: "Selective publicity, not a census; use only as confirmation for the specific call named.",
  },
];

// CGC receipts are terminal receipts by region and grain. They include grain
// arriving by all modes and are not a rail-only or company-level series.
export const RAIL_RECEIPT_SIGNALS: RailReceiptSignal[] = [
  {
    label: "Thunder Bay terminal receipts",
    valueKt: 197.4,
    geography: "region",
    period: "Week ended Dec 6, 2026",
    sourceLabel: "Canadian Grain Commission Grain Statistics Weekly",
    sourceUrl: "https://www.canada.ca/en/grain-commission/services/statistics/grain-statistics-weekly.html",
    limitation: "All-mode terminal receipts for the region; not rail-only and not split by company.",
  },
  {
    label: "Bay & Lakes terminal receipts",
    valueKt: 180.7,
    geography: "region",
    period: "Week ended Dec 6, 2026",
    sourceLabel: "Canadian Grain Commission Grain Statistics Weekly",
    sourceUrl: "https://www.canada.ca/en/grain-commission/services/statistics/grain-statistics-weekly.html",
    limitation: "All-mode terminal receipts for the region; not rail-only and not split by port or company.",
  },
  {
    label: "St. Lawrence terminal receipts",
    valueKt: 228.0,
    geography: "region",
    period: "Week ended Dec 6, 2026",
    sourceLabel: "Canadian Grain Commission Grain Statistics Weekly",
    sourceUrl: "https://www.canada.ca/en/grain-commission/services/statistics/grain-statistics-weekly.html",
    limitation: "All-mode terminal receipts for the region; not rail-only and not split by port or company.",
  },
  {
    label: "Rail tonnes destined to Thunder Bay",
    valueKt: 165,
    geography: "destination",
    period: "Crop week 18, Nov 29–Dec 5, 2026",
    sourceLabel: "CPKC Grain Performance Scorecard",
    sourceUrl: "https://www.cpkcr.com/en/our-markets/canadian-grain/grain-performance-scorecard",
    limitation: "One railway's destination tonnes; not terminal receipts and not split by receiving company.",
  },
  {
    label: "Rail cars unloaded at Thunder Bay",
    valueKt: null,
    geography: "port",
    period: "Week 17, Nov 23–29, 2026: 1,464 cars",
    sourceLabel: "Quorum Grain Monitor weekly update",
    sourceUrl: "https://quorumcorp.net/",
    limitation: "Port car unloads, not tonnes by commodity or receiving company.",
  },
];

// No defensible matched lineup/CGC calibration sample is published yet. The
// ledger history is too short and the Dec 16 lineup is a forward 14-day
// snapshot, while the latest CGC week in the page ends Dec 6. Keeping this
// empty is intentional: the UI reports insufficient sample instead of
// manufacturing a factor from unmatched windows.
export const LINEUP_CALIBRATION_OBSERVATIONS: CalibrationObservation[] = [];
