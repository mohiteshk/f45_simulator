#!/usr/bin/env python3
"""
Packages the F45 TV Simulator web app, 20 workout JSONs, and 117 offline GIFs
into a single signed standalone Android APK: F45_TV_Simulator.apk
"""
import shutil
import subprocess
import zipfile
from pathlib import Path
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
ANDROID_DIR = ROOT / "android"
BUILD_DIR = ANDROID_DIR / "build"
SDK_DIR = Path.home() / ".android-sdk"
BUILD_TOOLS = SDK_DIR / "build-tools" / "35.0.0"
PLATFORM_JAR = SDK_DIR / "platforms" / "android-35" / "android.jar"

AAPT2 = BUILD_TOOLS / "aapt2"
D8 = BUILD_TOOLS / "d8"
ZIPALIGN = BUILD_TOOLS / "zipalign"
APKSIGNER = BUILD_TOOLS / "apksigner"

KEYSTORE = ANDROID_DIR / "f45-tv-signing.jks"
KEY_ALIAS = "f45tv"
KEY_PASS = "f45tvsimulator"
OUTPUT_APK = ROOT / "F45_TV_Simulator.apk"


def run(cmd):
    print("+", " ".join(str(c) for c in cmd))
    subprocess.run([str(c) for c in cmd], check=True)


def generate_mipmap_icons():
    src_icon = Image.open(ROOT / "icons" / "icon-512.png").convert("RGBA")
    densities = {
        "mipmap-mdpi": 48,
        "mipmap-hdpi": 72,
        "mipmap-xhdpi": 96,
        "mipmap-xxhdpi": 144,
        "mipmap-xxxhdpi": 192,
    }
    for folder, size in densities.items():
        out_dir = ANDROID_DIR / "res" / folder
        out_dir.mkdir(parents=True, exist_ok=True)
        resized = src_icon.resize((size, size), Image.Resampling.LANCZOS)
        resized.save(out_dir / "ic_launcher.png")

        # Circular mask for ic_launcher_round.png
        mask = Image.new("L", (size, size), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, size, size), fill=255)
        round_img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        round_img.paste(resized, (0, 0), mask)
        round_img.save(out_dir / "ic_launcher_round.png")


def stage_assets():
    assets_dir = BUILD_DIR / "assets"
    if assets_dir.exists():
        shutil.rmtree(assets_dir)
    assets_dir.mkdir(parents=True, exist_ok=True)

    single_files = [
        "index.html",
        "master_index.json",
        "templates.json",
        "game_systems_schema.json",
        "exercise_gif_map.json",
        "workout_db_bundle.js",
        "gif_audit.html",
    ]
    for name in single_files:
        shutil.copy2(ROOT / name, assets_dir / name)

    for folder in ["workouts", "gifs", "icons"]:
        shutil.copytree(ROOT / folder, assets_dir / folder)

    return assets_dir


def ensure_keystore():
    if KEYSTORE.exists():
        return
    run([
        "keytool",
        "-genkeypair",
        "-v",
        "-keystore", KEYSTORE,
        "-alias", KEY_ALIAS,
        "-keyalg", "RSA",
        "-keysize", "2048",
        "-validity", "10000",
        "-storepass", KEY_PASS,
        "-keypass", KEY_PASS,
        "-dname", "CN=F45 TV Simulator, OU=Fitness, O=F45TV, L=Local, ST=Local, C=US",
    ])


def main():
    if not PLATFORM_JAR.exists() or not AAPT2.exists():
        raise RuntimeError(f"Android SDK missing under {SDK_DIR}")

    if BUILD_DIR.exists():
        shutil.rmtree(BUILD_DIR)
    BUILD_DIR.mkdir(parents=True, exist_ok=True)

    generate_mipmap_icons()
    assets_dir = stage_assets()

    res_zip = BUILD_DIR / "res.zip"
    gen_dir = BUILD_DIR / "gen"
    obj_dir = BUILD_DIR / "obj"
    dex_dir = BUILD_DIR / "dex"
    gen_dir.mkdir(parents=True, exist_ok=True)
    obj_dir.mkdir(parents=True, exist_ok=True)
    dex_dir.mkdir(parents=True, exist_ok=True)

    # 1. Compile Android resources
    run([AAPT2, "compile", "--dir", ANDROID_DIR / "res", "-o", res_zip])

    # 2. Link resources + manifest + assets into unaligned APK
    unaligned_apk = BUILD_DIR / "unaligned.apk"
    run([
        AAPT2, "link",
        "-o", unaligned_apk,
        "-I", PLATFORM_JAR,
        "--manifest", ANDROID_DIR / "AndroidManifest.xml",
        "--java", gen_dir,
        "-A", assets_dir,
        "--auto-add-overlay",
        res_zip,
    ])

    # 3. Compile Java sources (Java 11 bytecode for Android D8 compatibility)
    java_files = list((ANDROID_DIR / "src").rglob("*.java")) + list(gen_dir.rglob("*.java"))
    run([
        "javac",
        "--release", "11",
        "-classpath", PLATFORM_JAR,
        "-d", obj_dir,
        *java_files,
    ])

    # 4. Dex compiled classes with d8
    class_files = list(obj_dir.rglob("*.class"))
    run([
        D8,
        "--release",
        "--min-api", "24",
        "--lib", PLATFORM_JAR,
        "--output", dex_dir,
        *class_files,
    ])

    # 5. Add classes.dex to APK
    with zipfile.ZipFile(unaligned_apk, "a") as z:
        z.write(dex_dir / "classes.dex", "classes.dex")

    # 6. Align APK
    aligned_apk = BUILD_DIR / "aligned.apk"
    run([ZIPALIGN, "-p", "-f", "4", unaligned_apk, aligned_apk])

    # 7. Sign APK
    ensure_keystore()
    run([
        APKSIGNER, "sign",
        "--ks", KEYSTORE,
        "--ks-key-alias", KEY_ALIAS,
        "--ks-pass", f"pass:{KEY_PASS}",
        "--key-pass", f"pass:{KEY_PASS}",
        "--out", OUTPUT_APK,
        aligned_apk,
    ])

    # 8. Verify APK signature
    run([APKSIGNER, "verify", "--verbose", OUTPUT_APK])

    size_mb = OUTPUT_APK.stat().st_size / (1024 * 1024)
    print(f"\nSUCCESS: Built {OUTPUT_APK} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
