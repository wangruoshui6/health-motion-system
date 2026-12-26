"""
实验六：本地 Chinese-CLIP 拍照食物识别真实菜品批量准确率评测脚本。

使用方式：
1. 将实拍或收集的单主体菜品图片放入 docs/experiments/food_eval_samples/ 目录；
2. 命名格式为 `<food_name_关键词>_<序号>.jpg`，例如：
   - 番茄炒蛋_1.jpg
   - 白米饭_1.jpg
   - 鸡胸肉_1.jpg
   - 牛肉面_1.jpg
   - 香蕉_1.jpg
3. 运行：
   python docs/experiments/eval_food_recognition.py
脚本自动输出 Top-1 / Top-3 准确率、平均推理耗时，并保存明细 CSV 报告至 food_eval_report.csv。
"""
import csv
from pathlib import Path
import sys
from PIL import Image

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parents[1] / "backend"
SAMPLES_DIR = SCRIPT_DIR / "food_eval_samples"
REPORT_CSV = SCRIPT_DIR / "food_eval_report.csv"

sys.path.insert(0, str(BACKEND_DIR))


def main() -> None:
    SAMPLES_DIR.mkdir(parents=True, exist_ok=True)
    images = sorted(
        p for p in SAMPLES_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )
    if not images:
        print("=" * 72)
        print("【实验六】食物识别批量评测目录为空")
        print("=" * 72)
        print(f"请先将 15~20 张真实菜品图片放入：{SAMPLES_DIR}")
        print("命名规则：<真实菜名关键词>_<序号>.jpg（例如：番茄炒蛋_1.jpg、香蕉_1.jpg）")
        print("放好后重新运行本脚本即可生成 Top-1 / Top-3 准确率与 CSV 实验表。")
        return

    from app.engines.food.recognizer import get_food_recognizer

    rec = get_food_recognizer()
    rec.ensure_ready()

    top1_hits = 0
    top3_hits = 0
    latencies = []
    rows = []

    print("=" * 78)
    print(f"【实验六】本地 Chinese-CLIP 食物识别真实准确率评测（共 {len(images)} 张）")
    print("=" * 78)
    for img_path in images:
        expected = img_path.stem.split("_")[0].strip()
        pil_img = Image.open(img_path).convert("RGB")
        res = rec.recognize_pil(pil_img, top_k=3)
        cands = res["candidates"]
        names = [c["name"] for c in cands]
        lat = res["latency_ms"]
        latencies.append(lat)

        hit1 = expected in names[0] or names[0].startswith(expected)
        hit3 = any(expected in n or n.startswith(expected) for n in names[:3])
        if hit1:
            top1_hits += 1
        if hit3:
            top3_hits += 1

        print(
            f"- {img_path.name:<22} | 期望={expected:<8} | Top1={names[0]:<10} "
            f"({cands[0]['confidence_pct']:>4.1f}%) | Top1={'✓' if hit1 else '✗'} "
            f"Top3={'✓' if hit3 else '✗'} | {lat:>5.1f} ms"
        )
        rows.append(
            {
                "filename": img_path.name,
                "expected": expected,
                "top1": names[0],
                "top1_conf_pct": cands[0]["confidence_pct"],
                "top1_sim": cands[0]["cosine_sim"],
                "top2": names[1] if len(names) > 1 else "",
                "top3": names[2] if len(names) > 2 else "",
                "hit_top1": int(hit1),
                "hit_top3": int(hit3),
                "latency_ms": lat,
            }
        )

    n = len(images)
    avg_lat = sum(latencies) / n
    print("-" * 78)
    print(
        f"汇总：Top-1 准确率 = {top1_hits}/{n} ({top1_hits/n*100:.1f}%) | "
        f"Top-3 准确率 = {top3_hits}/{n} ({top3_hits/n*100:.1f}%) | "
        f"平均耗时 = {avg_lat:.1f} ms/张"
    )
    with open(REPORT_CSV, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
    print(f"已导出明细报告：{REPORT_CSV}")


if __name__ == "__main__":
    main()
