from app.services import elder_road_service


def test_elder_road_feature_reads_data_files(real_data_dir):
    feature = elder_road_service.elder_road_feature(real_data_dir)

    # 기준 교차로: 선정된 해만 기록, 합계는 연도별 값의 합
    known = [r for r in feature.anchor.series if r.accidents is not None]
    assert feature.anchor.years_recorded == len(known)
    assert feature.anchor.accidents == sum(r.accidents for r in known)
    assert feature.anchor.deaths == sum(r.deaths for r in known)

    # 반복 다발지역 요약은 40번 자료의 사이트 목록과 맞아야 한다
    sites = feature.hotspots
    assert feature.summary.hotspots == len(sites)
    repeat = [s for s in sites if s.streak >= 3]
    assert feature.summary.repeat3 == len(repeat)
    assert feature.summary.repeat3_out_zone == sum(not s.overlap for s in repeat)

    # 참고값(45번)에서 온 시뮬레이션 조건
    assert feature.crossing["speed_return_value"] < feature.crossing["speed_go_value"]
    assert feature.zones and feature.zone_polygons and feature.districts
