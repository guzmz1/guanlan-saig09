"""Verify the shipped ranker and its recorded evaluation without reading any photos."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODELS = ROOT / "models"
sys.path.insert(0, str(ROOT))


def check(condition, message):
    if not condition:
        raise SystemExit("检查未通过 · " + message)


def read_json(relpath):
    return json.loads((ROOT / relpath).read_text(encoding="utf-8-sig"))


def main():
    parser = argparse.ArgumentParser(description="检查发布权重、词条映射和历史排名记录")
    parser.add_argument("--all", action="store_true", help="同时校验五个基础模型与词表文件")
    args = parser.parse_args()
    manifest = read_json("models/checksums.json")
    for name, spec in manifest.items():
        if not args.all and name != "prompt_ranker.npz":
            continue
        path = MODELS / name
        check(path.is_file(), f"缺少 {name}")
        check(path.stat().st_size == spec["bytes"], f"{name} 文件大小不匹配")
        with path.open("rb") as f:
            check(hashlib.file_digest(f, "sha256").hexdigest() == spec["sha256"],
                  f"{name} SHA-256 不匹配")
        print(f"SHA-256 通过 · {name}")

    labels = read_json("training/labels.json")
    entries = read_json("static/prompts.json")
    catalog = {item["id"]: item for item in entries}
    ids = [int(i) for i in labels]
    check(len(catalog) == len(entries) == 60, "词库条数或编号有误")
    check(set(ids) == {i for i, entry in catalog.items() if entry["samples"]}, "词库标注有误")
    for i in ids:
        positives = labels[str(i)]
        check(len(positives) == len(set(positives)) == catalog[i]["samples"]
              and all(1 <= n <= 66 for n in positives), f"词条 {i} 正例有误")

    with np.load(MODELS / "prompt_ranker.npz", allow_pickle=False) as data:
        check(set(data.files) == {"ids", "weights"}, "参数文件字段有误")
        check(data["ids"].tolist() == ids, "标注顺序与权重列不同")
        w = data["weights"]
    check(w.shape == (512, 17) and w.dtype == np.float32, "权重形状或精度不符")
    check(np.isfinite(w).all() and np.allclose(np.linalg.norm(w, axis=0), 1), "向量归一化错误")

    from adapter import adapt
    from query import parse
    zero = np.zeros(512, dtype=np.float32)
    for col, i in enumerate(ids):
        entry = catalog[i]
        scale = 0.18 if i in (4, 5) else 0.07
        for phrase in [entry["text"], *entry["aliases"]]:
            adjusted, matched = adapt(phrase, zero)
            check(matched == i and np.allclose(adjusted, scale * w[:, col]), f"词条映射异常 · {phrase}")
    parsed = parse("下午三点后穿红色外套背黑色双肩包的人")
    check(parsed["start"] == "15:00" and adapt(parsed["text"], zero)[1] == 51, "时间组合查询有误")
    check(adapt("未登记的测试短语", zero)[1] is None, "未登记短语被错误加权")
    print("17 项词条、别名与加权系数检查通过")

    rows = read_json("training/metrics.json")
    check(len(rows) == len({r["id"] for r in rows}) == 12, "评测条数有误")
    for r in rows:
        check(r["id"] in ids and catalog[r["id"]]["text"] == r["query"], "评测词条不匹配")
        check(r["positives"] and all(1 <= n <= 22 for n in [*r["positives"], r["before"], r["after"]]),
              "留出集编号或名次越界")
    for k in (1, 5):
        hits = [sum(r[field] <= k for r in rows) for field in ("before", "after")]
        print(f"历史排名汇总 · Top {k} · {hits[0]}/{len(rows)} → {hits[1]}/{len(rows)}")
    print("以上为静态校验与历史数据汇总。未读取图片或重新执行检索。")


if __name__ == "__main__":
    main()
