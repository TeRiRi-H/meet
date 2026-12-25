import json
from pathlib import Path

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

    def list_cities(self) -> list[dict[str, str]]:
        return [
            {
                "city": ds.city,
                "city_name": ds.city_name,
                "city_code": ds.city_code,
                "adcode": ds.adcode,
            }
            for ds in self._datasets.values()
        ]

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
