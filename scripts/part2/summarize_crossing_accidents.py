"""Reproduce the aggregated signal/age table without exporting accident identifiers."""
import argparse
import pandas as pd

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("input", help="67_서울_전체보행사고_공간환경_결합.csv")
    parser.add_argument("output")
    args = parser.parse_args()
    d = pd.read_csv(args.input, low_memory=False)
    ages = ["12세 이하", "13-19세", "20-29세", "30-39세", "40-49세", "50-59세", "60-64세", "65세 이상"]
    outside = d["official_outside_crossing_query"].fillna(False).astype(bool)
    d = d[(d["피해운전자 차종"] == "보행자") &
          d["피해운전자 연령대"].isin(ages) &
          (d["사고유형_소분류"] == "횡단중") &
          (d["crosswalk_point_distance_m"] <= 15) &
          ~outside]
    rows = []
    for sig in ["설치", "미설치"]:
        for age in ages:
            g = d[(d["nearest_crosswalk_보행신호등_설치상태"] == sig) &
                  (d["피해운전자 연령대"] == age)]
            n = len(g)
            counts = [(g["법규위반"] == v).sum() for v in
                      ["안전운전불이행", "보행자보호의무위반", "신호위반"]]
            rows.append([sig, age, n, *counts, *[round(100*c/n, 1) if n else None for c in counts]])
    pd.DataFrame(rows, columns=["sig","age","n","osi","ppv","sigv","osi%","ppv%","sig%"]).to_csv(args.output, index=False)

if __name__ == "__main__":
    main()
