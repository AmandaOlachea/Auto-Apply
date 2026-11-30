"""Build, sign and verify the Android client with JDK and Android SDK tools."""

import hashlib
import os
import secrets
import subprocess
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "android"
RUNTIME = ROOT / ".runtime"
SDK = Path(os.environ.get("ANDROID_HOME") or RUNTIME / "android-sdk")
TOOLS = SDK / "build-tools/36.0.0"
PLATFORM = SDK / "platforms/android-36/android.jar"
OUTPUT = ROOT / "web/public/downloads/AutoApply.apk"
ALIAS = "autoapply"


def run(*command, env=None):
    subprocess.run(list(map(str, command)), check=True, env=env)


def signing_key():
    home = RUNTIME / "android-signing"
    home.mkdir(mode=0o700, exist_ok=True)
    key = home / "release.p12"
    password = home / "password"
    if key.exists() != password.exists():
        raise RuntimeError("Restore both files from your Android signing backup.")
    if not key.exists():
        with password.open("x", encoding="ascii") as file:
            password.chmod(0o600)
            file.write(secrets.token_urlsafe(42))
        env = dict(os.environ, APK_STORE_PASS=password.read_text(encoding="ascii"))
        run(
            "keytool",
            "-genkeypair",
            "-storetype",
            "PKCS12",
            "-keystore",
            key,
            "-alias",
            ALIAS,
            "-storepass:env",
            "APK_STORE_PASS",
            "-keypass:env",
            "APK_STORE_PASS",
            "-keyalg",
            "RSA",
            "-keysize",
            "3072",
            "-validity",
            "10000",
            "-dname",
            "CN=AutoApply Personal",
            env=env,
        )
        key.chmod(0o600)
    return key, dict(os.environ, APK_STORE_PASS=password.read_text(encoding="ascii"))


def build(work):
    aapt = TOOLS / ("aapt2.exe" if os.name == "nt" else "aapt2")
    align = TOOLS / ("zipalign.exe" if os.name == "nt" else "zipalign")
    signer = TOOLS / "lib/apksigner.jar"
    if not PLATFORM.is_file() or not aapt.is_file():
        raise SystemExit(
            "Install SDK platform 36 and build-tools 36.0.0 (see ANDROID.md)."
        )
    classes = work / "classes"
    gen = work / "generated"
    dex = work / "dex"
    tests = work / "tests"
    for directory in [classes, gen, dex, tests]:
        directory.mkdir()
    origin = HERE / "src/app/autoapply/mobile/WorkspaceOrigin.java"
    run(
        "javac",
        "--release",
        "8",
        "-d",
        tests,
        origin,
        HERE / "tests/WorkspaceOriginTest.java",
    )
    run("java", "-cp", tests, "app.autoapply.mobile.WorkspaceOriginTest")
    run(aapt, "compile", "--dir", HERE / "res", "-o", work / "resources.zip")
    unsigned = work / "unsigned.apk"
    run(
        aapt,
        "link",
        "-o",
        unsigned,
        "-I",
        PLATFORM,
        "--manifest",
        HERE / "AndroidManifest.xml",
        "--java",
        gen,
        work / "resources.zip",
    )
    run(
        "javac",
        "--release",
        "8",
        "-encoding",
        "UTF-8",
        "-cp",
        PLATFORM,
        "-d",
        classes,
        *sorted((HERE / "src").rglob("*.java")),
        *gen.rglob("*.java"),
    )
    with zipfile.ZipFile(work / "classes.jar", "w") as jar:
        for file in sorted(classes.rglob("*.class")):
            jar.write(file, file.relative_to(classes))
    run(
        "java",
        "-cp",
        TOOLS / "lib/d8.jar",
        "com.android.tools.r8.D8",
        "--release",
        "--min-api",
        "29",
        "--lib",
        PLATFORM,
        "--output",
        dex,
        work / "classes.jar",
    )
    with zipfile.ZipFile(unsigned, "a") as apk:
        apk.write(
            dex / "classes.dex", "classes.dex", compress_type=zipfile.ZIP_DEFLATED
        )
    aligned = work / "aligned.apk"
    signed = work / "AutoApply.apk"
    run(align, "-f", "4", unsigned, aligned)
    key, env = signing_key()
    run(
        "java",
        "-jar",
        signer,
        "sign",
        "--v4-signing-enabled",
        "false",
        "--ks",
        key,
        "--ks-key-alias",
        ALIAS,
        "--ks-pass",
        "env:APK_STORE_PASS",
        "--key-pass",
        "env:APK_STORE_PASS",
        "--out",
        signed,
        aligned,
        env=env,
    )
    run("java", "-jar", signer, "verify", "--verbose", "--print-certs", signed)
    run(align, "-c", "4", signed)
    run(aapt, "dump", "badging", signed)
    OUTPUT.parent.mkdir(exist_ok=True, parents=True)
    signed.replace(OUTPUT)
    print("Built", OUTPUT, "SHA256", hashlib.sha256(OUTPUT.read_bytes()).hexdigest())


if __name__ == "__main__":
    RUNTIME.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=RUNTIME) as temp:
        build(Path(temp))
