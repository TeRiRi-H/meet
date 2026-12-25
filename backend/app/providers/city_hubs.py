import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

DEFAULT_CITIES_DIR = Path(__file__).resolve().parents[3] / "data" / "cities"


class Coord(BaseModel):
    lng: float = Field(ge=-180.0, le=180.0)
    lat: float = Field(ge=-90.0, le=90.0)


class CityHub(BaseModel):
    id: str
    name: str
    aliases: list[str] = Field(default_factory=list)
    lng: float
    lat: float
    business_area: str
    lines: list[str] = Field(default_factory=list)
    is_hot_area: bool = False
    city: str = ""
    city_name: str = ""
    city_code: str = ""
    adcode: str = ""

    @property
    def coord(self) -> Coord:
        return Coord(lng=self.lng, lat=self.lat)


class CityDataset(BaseModel):
    city: str
    city_name: str
    city_code: str
    adcode: str
    hubs: list[CityHub]


# Built-in catalog of 38 major Chinese cities (city, city_name, city_code, adcode, is_popular).
_CHINA_CITY_ROWS: tuple[tuple[str, str, str, str, bool], ...] = (
    ("beijing", "北京", "010", "110000", True),
    ("shanghai", "上海", "021", "310000", True),
    ("guangzhou", "广州", "020", "440100", True),
    ("shenzhen", "深圳", "0755", "440300", True),
    ("hangzhou", "杭州", "0571", "330100", True),
    ("chengdu", "成都", "028", "510100", True),
    ("nanjing", "南京", "025", "320100", True),
    ("wuhan", "武汉", "027", "420100", True),
    ("chongqing", "重庆", "023", "500000", True),
    ("xian", "西安", "029", "610100", True),
    ("suzhou", "苏州", "0512", "320500", False),
    ("tianjin", "天津", "022", "120000", False),
    ("changsha", "长沙", "0731", "430100", False),
    ("zhengzhou", "郑州", "0371", "410100", False),
    ("qingdao", "青岛", "0532", "370200", False),
    ("xiamen", "厦门", "0592", "350200", False),
    ("hefei", "合肥", "0551", "340100", False),
    ("ningbo", "宁波", "0574", "330200", False),
    ("fuzhou", "福州", "0591", "350100", False),
    ("wuxi", "无锡", "0510", "320200", False),
    ("jinan", "济南", "0531", "370100", False),
    ("shenyang", "沈阳", "024", "210100", False),
    ("dalian", "大连", "0411", "210200", False),
    ("kunming", "昆明", "0871", "530100", False),
    ("harbin", "哈尔滨", "0451", "230100", False),
    ("foshan", "佛山", "0757", "440600", False),
    ("dongguan", "东莞", "0769", "441900", False),
    ("changchun", "长春", "0431", "220100", False),
    ("nanning", "南宁", "0771", "450100", False),
    ("shijiazhuang", "石家庄", "0311", "130100", False),
    ("taiyuan", "太原", "0351", "140100", False),
    ("nanchang", "南昌", "0791", "360100", False),
    ("guiyang", "贵阳", "0851", "520100", False),
    ("haikou", "海口", "0898", "460100", False),
    ("lanzhou", "兰州", "0931", "620100", False),
    ("zhuhai", "珠海", "0756", "440400", False),
    ("wenzhou", "温州", "0577", "330300", False),
    ("changzhou", "常州", "0519", "320400", False),
)

CHINA_CITIES_CATALOG: tuple[dict[str, Any], ...] = tuple(
    {
        "city": slug,
        "city_name": name,
        "city_code": city_code,
        "adcode": adcode,
        "is_popular": is_popular,
    }
    for slug, name, city_code, adcode, is_popular in _CHINA_CITY_ROWS
)

_CATALOG_LOOKUP: dict[str, dict[str, Any]] = {}
for _entry in CHINA_CITIES_CATALOG:
    _CATALOG_LOOKUP[_entry["city"]] = _entry
    _CATALOG_LOOKUP[_entry["city_name"]] = _entry
    _CATALOG_LOOKUP[f"{_entry['city_name']}市"] = _entry
    _CATALOG_LOOKUP[_entry["city_code"]] = _entry
    _CATALOG_LOOKUP[_entry["adcode"]] = _entry


def lookup_catalog_city(city: str) -> dict[str, Any] | None:
    key = city.strip().lower()
    if key in _CATALOG_LOOKUP:
        return _CATALOG_LOOKUP[key]
    return _CATALOG_LOOKUP.get(key.removesuffix("市"))


class CityHubRegistry:
    """In-memory static subway station & commercial hub registry (0 external API calls)."""

    def __init__(self, data_dir: Path | None = None, cities: list[str] | None = None) -> None:
        self._data_dir = data_dir or DEFAULT_CITIES_DIR
        self._datasets: dict[str, CityDataset] = {}
        self._city_lookup: dict[str, str] = {}
        self._load(cities)

    def _load(self, cities: list[str] | None) -> None:
        if not self._data_dir.exists():
            return
        allowed = {item.strip().lower() for item in cities} if cities else None
        for json_path in sorted(self._data_dir.glob("*.json")):
            if allowed is not None and json_path.stem.lower() not in allowed:
                continue
            raw = json.loads(json_path.read_text(encoding="utf-8"))
            dataset = CityDataset.model_validate(raw)
            hydrated_hubs = [
                hub.model_copy(
                    update={
                        "city": dataset.city,
                        "city_name": dataset.city_name,
                        "city_code": dataset.city_code,
                        "adcode": dataset.adcode,
                    }
                )
                for hub in dataset.hubs
            ]
            dataset = dataset.model_copy(update={"hubs": hydrated_hubs})
            key = dataset.city.lower()
            self._datasets[key] = dataset
            self._city_lookup[key] = key
            self._city_lookup[dataset.city_name.lower()] = key
            self._city_lookup[dataset.city_name.removesuffix("市").lower()] = key
            self._city_lookup[dataset.city_code] = key

    def resolve_city(self, city: str) -> CityDataset | None:
        canonical = self._city_lookup.get(city.strip().lower())
        if not canonical:
            return None
        return self._datasets.get(canonical)

    def resolve_city_meta(self, city: str) -> tuple[str, str] | None:
        ds = self.resolve_city(city)
        if ds is not None:
            return ds.city_code, ds.adcode
        entry = lookup_catalog_city(city)
        if entry is not None:
            return str(entry["city_code"]), str(entry["adcode"])
        return None

    def list_cities(self) -> list[dict[str, Any]]:
        result: list[dict[str, Any]] = []
        seen: set[str] = set()
        for ds in self._datasets.values():
            key = ds.city.lower()
            seen.add(key)
            cat = lookup_catalog_city(key)
            result.append(
                {
                    "city": ds.city,
                    "city_name": ds.city_name,
                    "city_code": ds.city_code,
                    "adcode": ds.adcode,
                    "has_local_hubs": True,
                    "is_popular": bool(cat["is_popular"]) if cat else True,
                }
            )
        for entry in CHINA_CITIES_CATALOG:
            if entry["city"] in seen:
                continue
            result.append(
                {
                    "city": entry["city"],
                    "city_name": entry["city_name"],
                    "city_code": entry["city_code"],
                    "adcode": entry["adcode"],
                    "has_local_hubs": False,
                    "is_popular": bool(entry["is_popular"]),
                }
            )
        return result

    def get_hot_areas(self, city: str) -> list[CityHub]:
        dataset = self.resolve_city(city)
        if not dataset:
            return []
        return [hub for hub in dataset.hubs if hub.is_hot_area]

    def get_all_hubs(self, city: str) -> list[CityHub]:
        dataset = self.resolve_city(city)
        if not dataset:
            return []
        return list(dataset.hubs)

    def search_hubs(self, city: str, query: str = "", limit: int = 10) -> list[CityHub]:
        dataset = self.resolve_city(city)
        if not dataset:
            return []
        normalized = query.strip().lower()
        if not normalized:
            hot = [hub for hub in dataset.hubs if hub.is_hot_area]
            rest = [hub for hub in dataset.hubs if not hub.is_hot_area]
            return (hot + rest)[:limit]

        scored: list[tuple[tuple[int, int, str], CityHub]] = []
        for hub in dataset.hubs:
            score = self._match_score(hub, normalized)
            if score is not None:
                scored.append(((score, 0 if hub.is_hot_area else 1, hub.name), hub))
        scored.sort(key=lambda pair: pair[0])
        return [hub for _, hub in scored[:limit]]

    @staticmethod
    def _match_score(hub: CityHub, query: str) -> int | None:
        name = hub.name.lower()
        bare_name = name.removesuffix("站")
        if query in (name, bare_name):
            return 0
        if bare_name.startswith(query) or name.startswith(query):
            return 1
        if query in name:
            return 2
        lower_aliases = [alias.lower() for alias in hub.aliases]
        if query in lower_aliases:
            return 3
        if any(query in alias for alias in lower_aliases):
            return 4
        if query in hub.business_area.lower():
            return 5
        if any(query in line.lower() for line in hub.lines):
            return 6
        return None
