import time

from app.providers.city_hubs import CityHubRegistry


def test_city_hub_search_exact_alias_and_latency() -> None:
    registry = CityHubRegistry()
    cities = {item["city"] for item in registry.list_cities()}
    assert {"beijing", "shanghai"}.issubset(cities)

    exact = registry.search_hubs("beijing", "国贸")
    assert exact
    assert exact[0].name == "国贸站"
    assert exact[0].adcode == "110000"

    alias = registry.search_hubs("北京", "三里屯")
    assert alias
    assert alias[0].name == "团结湖站"

    sh_alias = registry.search_hubs("021", "iapm")
    assert sh_alias
    assert sh_alias[0].name == "陕西南路站"

    start = time.perf_counter()
    results = registry.search_hubs("shanghai", "徐家汇")
    elapsed_ms = (time.perf_counter() - start) * 1000
    assert results and results[0].name == "徐家汇站"
    assert elapsed_ms < 20.0


def test_city_hub_unknown_city_returns_empty() -> None:
    registry = CityHubRegistry()
    assert registry.search_hubs("hangzhou", "西湖") == []
    assert registry.get_hot_areas("unknown") == []
