import io
import os
from pathlib import Path
from PIL import Image, ImageOps

# tkinter 选择对话框
import tkinter as tk
from tkinter import filedialog

# 兼容不同 Pillow 版本的重采样常量
try:
    RESAMP = Image.Resampling.LANCZOS
except AttributeError:
    RESAMP = Image.LANCZOS

MAX_BYTES = int(1.98 * 1024 * 1024)

def select_paths_via_gui():
    """使用 tkinter 选择待处理文件夹与附加图片路径。"""
    root = tk.Tk()
    root.withdraw()  # 隐藏主窗体

    base_dir = filedialog.askdirectory(title="选择待处理文件夹(最多二级目录)")
    if not base_dir:
        print("已取消：未选择待处理文件夹。")
        return None, None

    ref_img_path = filedialog.askopenfilename(
        title="选择附加图片",
        filetypes=[("JPEG 图片", "*.jpg *.jpeg;*.JPG;*.JPEG"), ("所有文件", "*.*")]
    )
    if not ref_img_path:
        print("已取消：未选择附加图片。")
        return None, None

    return Path(base_dir), Path(ref_img_path)

def non_conflicting_path(target_path: Path) -> Path:
    """
    如果目标文件已存在，自动追加序号避免覆盖：
    xxx_合成.jpg -> xxx_合成_1.jpg -> xxx_合成_2.jpg ...
    """
    if not target_path.exists():
        return target_path
    stem = target_path.stem
    suffix = target_path.suffix
    i = 1
    while True:
        candidate = target_path.with_name(f"{stem}_{i}{suffix}")
        if not candidate.exists():
            return candidate
        i += 1

def save_with_limit(img, save_path, max_bytes=MAX_BYTES):
    steps = [(100, 1.0), (80, 1.0), (80, 0.8), (64, 0.8)]
    w, h = img.size
    for i, (quality, scale) in enumerate(steps, 1):
        if scale != 1.0:
            work = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), RESAMP)
        else:
            work = img
        buf = io.BytesIO()
        work.save(buf, format="JPEG", quality=quality, optimize=True, subsampling=0)
        size_bytes = buf.tell()
        if size_bytes <= max_bytes:
            with open(save_path, "wb") as f:
                f.write(buf.getvalue())
            if i == 1:
                print(f"       ({size_bytes/1024/1024:.2f}MB)")
            else:
                print(f"       (步{i}: quality={quality}, scale={scale*100:.0f}%, {size_bytes/1024/1024:.2f}MB)")
            return True
    manual_path = save_path.with_stem(save_path.stem + "_手工压缩")
    manual_path = non_conflicting_path(manual_path)
    img.save(manual_path, quality=100, optimize=True, subsampling=0)
    print(f"       [转人工] 四步压缩后仍超限，原图已保存为: {manual_path.name}")
    return False

def process_images(base_path: Path, ref_path: Path):
    """遍历基础目录的二级子目录，按要求左右拼接并将结果保存到源图所在目录。"""
    if not base_path.exists():
        print(f"错误：基础目录不存在 - {base_path}")
        return
    if not ref_path.exists():
        print(f"错误：基准图片不存在 - {ref_path}")
        return

    # 加载并EXIF纠正基准图片
    try:
        base_img = Image.open(ref_path)
        base_img = ImageOps.exif_transpose(base_img)
        base_img = base_img.convert("RGB")
        base_w, base_h = base_img.size
        print(f"成功加载基准图片: {ref_path.name}，尺寸: {base_w}x{base_h}")
    except Exception as e:
        print(f"无法打开基准图片: {e}")
        return

    total = 0
    success = 0
    failed = 0

    for root, dirs, files in os.walk(base_path):
        # 仅处理“基础目录/一级子文件夹”中的文件（即二级路径）
        rel_parts = Path(root).relative_to(base_path).parts
        if len(rel_parts) == 1:  # 在第一层子文件夹内
            for filename in files:
                if filename.lower().endswith((".jpg", ".jpeg")):
                    total += 1
                    source_file_path = Path(root) / filename
                    try:
                        # 打开源图并EXIF纠正
                        src_img = Image.open(source_file_path)
                        src_img = ImageOps.exif_transpose(src_img)
                        src_img = src_img.convert("RGB")
                        src_w, src_h = src_img.size

                        # 将基准图按源图高度等比缩放
                        ratio = src_h / base_h
                        new_base_w = max(1, int(round(base_w * ratio)))
                        resized_base_img = base_img.resize((new_base_w, src_h), RESAMP)

                        # 生成新画布并左右拼接
                        new_img = Image.new("RGB", (src_w + new_base_w, src_h))
                        new_img.paste(src_img, (0, 0))
                        new_img.paste(resized_base_img, (src_w, 0))

                        # 保存到源图所在目录，命名含“_合成”
                        save_name = f"{source_file_path.stem}_合成{source_file_path.suffix.lower()}"
                        save_path = source_file_path.with_name(save_name)
                        save_path = non_conflicting_path(save_path)

                        if save_with_limit(new_img, save_path):
                            print(f"[成功] {source_file_path} -> {save_path.name}")
                            success += 1
                        else:
                            print(f"[失败] {source_file_path} -> 需人工压缩")
                            failed += 1
                    except Exception as e:
                        print(f"[失败] {source_file_path} - {e}")
                        failed += 1

    print("\n================ 处理完成 ================")
    print(f"目标图片总数：{total}")
    print(f"成功：{success}，失败：{failed}")
    print("==========================================")

def main():
    base_dir, ref_img = select_paths_via_gui()
    if base_dir and ref_img:
        process_images(base_dir, ref_img)

if __name__ == "__main__":
    main()
