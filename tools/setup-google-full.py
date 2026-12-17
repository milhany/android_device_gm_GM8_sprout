#!/usr/bin/env python3
"""Stage an opt-in Android 11 Google app extension, preserving the core GApps."""
import argparse
import gzip
import hashlib
import pathlib
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

PIN = "6efebbd3f4e678376a931e8a4140dce6af0388fc"
# Google Phone uses its own signing key, not the GMS/Play Store signing key.
# Independently published fingerprint:
# https://www.apkmirror.com/apk/google-inc/google-phone/phone-by-google-231-0-952419094-release/
DIALER_CERT = "e2d049f3a01192f620b1240615fa8c13badc553c22bc6fddfca45c84d8fc545d"
# Module, archive subdirectory, package ID, privileged, required module.
APPS = [
    ("GM8GoogleDialer", "privileged_apps/GoogleDialer/GoogleDialer.apk", "com.google.android.dialer", True, "com.google.android.dialer.support"),
    ("GM8GoogleContacts", "apps/GoogleContacts/GoogleContacts.apk", "com.google.android.contacts", False, ""),
    ("GM8GoogleMessages", "apps/PrebuiltBugle/PrebuiltBugle.apk", "com.google.android.apps.messaging", False, ""),
    ("GM8Gboard", "apps/LatinIMEGooglePrebuilt/LatinIMEGooglePrebuilt.apk", "com.google.android.inputmethod.latin", False, ""),
    ("GM8GoogleGmail", "apps/PrebuiltGmail/PrebuiltGmail.apk", "com.google.android.gm", False, ""),
    ("GM8GoogleMaps", "apps/Maps/Maps.apk", "com.google.android.apps.maps", False, ""),
    ("GM8GooglePhotos", "apps/Photos/Photos.apk", "com.google.android.apps.photos", False, ""),
    ("GM8GoogleYouTube", "apps/YouTube/YouTube.apk", "com.google.android.youtube", False, ""),
    ("GM8GoogleDrive", "apps/Drive/Drive.apk", "com.google.android.apps.docs", False, ""),
    ("GM8GoogleCalendar", "apps/CalendarGooglePrebuilt/CalendarGooglePrebuilt.apk", "com.google.android.calendar", False, ""),
    ("GM8GoogleChrome", "apps/Chrome/Chrome.apk.gz", "com.android.chrome", False, "GM8GoogleTrichrome"),
    ("GM8GoogleTrichrome", "apps/TrichromeLibrary/TrichromeLibrary.apk.gz", "com.google.android.trichromelibrary", False, ""),
]

def run(*args):
    try:
        return subprocess.check_output([str(a) for a in args], text=True, stderr=subprocess.STDOUT)
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"{args[0]} failed: {exc.output[-4000:]}") from exc

def sha(path, algorithm="sha256"):
    h = hashlib.new(algorithm)
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024*1024), b""):
            h.update(block)
    return h.hexdigest()

def tool(root, name):
    built = root / "out/host/linux-x86/bin" / name
    if built.is_file():
        return str(built)
    found = shutil.which(name)
    if not found:
        raise RuntimeError(f"Missing {name}; install aapt/apksigner or build host tools first")
    return found

def metadata(aapt, path):
    output = run(aapt, "dump", "badging", path)
    package = re.search(r"^package: name='([^']+)'", output, re.M)
    min_sdk = re.search(r"^sdkVersion:'(\d+)'", output, re.M)
    if not package:
        raise RuntimeError(f"Missing package or minSdk: {path}")
    native = re.search(r"^native-code:(.*)$", output, re.M)
    if min_sdk and int(min_sdk[1]) > 30:
        raise RuntimeError(f"minSdk too high: {path}")
    if native and not any(x in native[1] for x in ("'arm64-v8a'", "'armeabi-v7a'", "'armeabi'")):
        raise RuntimeError(f"No compatible ARM native ABI: {path}")
    return package[1]

def certificates(signer, path, require_modern=True):
    output = run(signer, "verify", "--verbose", "--print-certs",
                 "--min-sdk-version", "30", "--max-sdk-version", "30", path)
    if require_modern and not re.search(r"Verified using v[23] scheme .*: true", output):
        raise RuntimeError(f"No verified v2/v3 signature for Android 11: {path}")
    digests = set(re.findall(r"^Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]+)", output, re.M))
    if not digests:
        raise RuntimeError(f"No signer digest: {path}")
    return {x.lower() for x in digests}

def pinned_file(repo, rel):
    path = repo / rel
    if not path.is_file():
        raise RuntimeError(f"Missing sparse-checkout input: {rel}")
    expected = run("git", "-C", repo, "rev-parse", f"{PIN}:{rel}").strip()
    actual = run("git", "-C", repo, "hash-object", path).strip()
    if actual != expected:
        raise RuntimeError(f"Modified or unexpected object: {rel}")
    return path

def allowlist(path, package):
    root = ET.parse(path).getroot()
    for node in root.findall("privapp-permissions"):
        if node.get("package") == package:
            return {x.get("name") for x in node.findall("permission")}
    return set()

def xml_block(xmltree, tag):
    # aapt1 prints nested elements with indentation and A: attributes.
    lines = xmltree.splitlines()
    for i, line in enumerate(lines):
        if re.match(r"^\s*E: " + re.escape(tag) + r"(?:\s|$)", line):
            indent = len(line) - len(line.lstrip())
            end = i + 1
            while end < len(lines) and len(lines[end]) - len(lines[end].lstrip()) > indent:
                end += 1
            yield "\n".join(lines[i:end])

def static_info(block):
    name = re.search(r'android:name\([^)]*\)="([^"]+)"', block)
    version = re.search(r'android:version\([^)]*\)=\(type 0x[0-9a-fA-F]+\)(0x[0-9a-fA-F]+|\d+)', block)
    if not name or not version:
        raise RuntimeError("Could not parse static library name/version from aapt")
    return name[1], int(version[1], 0)

def check_chrome(aapt, stage, certs):
    chrome = run(aapt, "dump", "xmltree", stage/"apks/GM8GoogleChrome.apk", "AndroidManifest.xml")
    lib = run(aapt, "dump", "xmltree", stage/"apks/GM8GoogleTrichrome.apk", "AndroidManifest.xml")
    declared = [static_info(b) for b in xml_block(lib, "static-library")]
    for block in xml_block(chrome, "uses-static-library"):
        info = static_info(block)
        if info[0] != "com.google.android.trichromelibrary":
            continue
        if info not in declared:
            raise RuntimeError(f"Chrome static library version mismatch: {info}, {declared}")
        digest = re.search(r'android:certDigest\([^)]*\)="([^"]+)"', block)
        if not digest or digest[1].replace(":", "").lower() not in certs["GM8GoogleTrichrome"]:
            raise RuntimeError("Chrome static library signing certificate mismatch")
        return
    raise RuntimeError("Chrome has no expected Trichrome static library declaration")

def component_attr(block, name):
    match = re.search(r'^\s*A: android:' + re.escape(name) + r'\([^)]*\)="([^"]+)"', block, re.M)
    return match[1] if match else None

def component_boolean(block, name):
    # The first matching attribute is on the component itself in aapt1 xmltree.
    match = re.search(r"^\s*A: android:" + re.escape(name) +
                      r"\([^)]*\)=\(type 0x12\)(0x[0-9a-fA-F]+|\d+)", block, re.M)
    return bool(int(match[1], 0)) if match else None

def exported_component(block):
    if component_boolean(block, "enabled") is False:
        return False
    exported = component_boolean(block, "exported")
    # Android 11 defaults exported to true for activities with intent filters.
    return exported is True or (exported is None and "E: intent-filter" in block)

def check_dialer(aapt, stage):
    manifest = run(aapt, "dump", "xmltree", stage/"apks/GM8GoogleDialer.apk", "AndroidManifest.xml")
    # The actual pinned R APK declares this exported compatibility alias, not
    # necessarily the older class name present in later GApps overlays.
    activity = "com.google.android.apps.dialer.extensions.GoogleDialtactsActivity"
    incall = "com.android.incallui.InCallServiceImpl"
    real_activities = list(xml_block(manifest, "activity"))
    aliases = list(xml_block(manifest, "activity-alias"))
    all_activities = real_activities + aliases
    alias = next((b for b in aliases if component_attr(b, "name") == activity), None)
    if not alias or not exported_component(alias):
        raise RuntimeError("Expected exported Google Phone compatibility alias not found")
    target = component_attr(alias, "targetActivity")
    if not target or not any(component_attr(b, "name") == target and
                             component_boolean(b, "enabled") is not False for b in real_activities):
        raise RuntimeError(f"Google Phone alias target is not a declared enabled activity: {target}")
    # Telecom uses the explicit alias. The package's ACTION_DIAL intent filter
    # can instead be on its target or a separate exported activity/alias.
    dial_handlers = [component_attr(b, "name") for b in all_activities
                     if exported_component(b) and '"android.intent.action.DIAL"' in b]
    if not dial_handlers:
        raise RuntimeError("Google Phone has no exported ACTION_DIAL handler")
    services = list(xml_block(manifest, "service"))
    service = next((b for b in services if component_attr(b, "name") == incall), None)
    if (not service or not exported_component(service)
            or component_attr(service, "permission") != "android.permission.BIND_INCALL_SERVICE"
            or '"android.telecom.InCallService"' not in service
            or '"android.telecom.IN_CALL_SERVICE_UI"' not in service
            or component_boolean(service, "directBootAware") is not True):
        raise RuntimeError("Expected exported direct-boot-aware Google InCallService not found")
    if not any(exported_component(b) and '"android.intent.action.MAIN"' in b
               and '"android.intent.category.LAUNCHER"' in b for b in all_activities):
        print("WARN: manifest has no clearly exported launcher entry; verify Google Phone icon on hardware")
    print(f"Google Phone alias: {activity} -> {target}; ACTION_DIAL handlers: {', '.join(dial_handlers)}")
    return activity, incall

def write_overlay(stage, activity, incall):
    base = stage/"overlay/frameworks/base/core/res/res/values"
    telecom = stage/"overlay/packages/services/Telecomm/res/values"
    base.mkdir(parents=True)
    telecom.mkdir(parents=True)
    def write(path, values):
        resources = ET.Element("resources")
        for key, value in values.items():
            ET.SubElement(resources, "string", {"name": key, "translatable": "false"}).text = value
        ET.indent(resources)
        ET.ElementTree(resources).write(path/"gm8_google_full.xml", encoding="utf-8", xml_declaration=True)
    write(base, {"config_defaultDialer": "com.google.android.dialer",
                 "config_defaultSms": "com.google.android.apps.messaging",
                 "default_sms_application": "com.google.android.apps.messaging"})
    write(telecom, {"dialer_default_class": activity, "incall_default_class": incall})

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=pathlib.Path, help="pinned RePixelExperience eleven sparse checkout")
    p.add_argument("--root", type=pathlib.Path, default=pathlib.Path.cwd())
    p.add_argument("--dialer-reference", type=pathlib.Path, help="optional independently trusted Google Phone APK to confirm the pinned Phone signer")
    args = p.parse_args()
    root, source = args.root.resolve(), args.source.resolve()
    if not (root/"build/make/core/app_prebuilt_internal.mk").is_file():
        raise RuntimeError("Run from the LineageOS 18.1 source root")
    if run("git", "-C", source, "rev-parse", "HEAD").strip() != PIN:
        raise RuntimeError("Archive checkout does not match pinned commit")
    aapt, signer = tool(root, "aapt"), tool(root, "apksigner")
    core = root/"vendor/gapps"
    common = core/"common/proprietary/product"
    permissions = common/"etc/permissions/privapp-permissions-google-p.xml"
    pe_permissions = pinned_file(source, "product/blobs/etc/permissions/privapp-permissions-google-p.xml")
    expected = allowlist(pe_permissions, "com.google.android.dialer")
    existing = allowlist(permissions, "com.google.android.dialer")
    if not expected or not expected.issubset(existing):
        raise RuntimeError("Existing MindTheGapps Dialer allowlist differs; review, do not grant new privileges automatically")
    jar = common/"framework/com.google.android.dialer.support.jar"
    pe_jar = pinned_file(source, "product/packages/privileged_apps/GoogleDialer/com.google.android.dialer.support.jar")
    if sha(jar) != sha(pe_jar):
        raise RuntimeError("Existing Dialer support JAR differs from reference")
    core_xml = common/"etc/permissions/com.google.android.dialer.support.xml"
    if not any(x.get("name") == "com.google.android.dialer.support" and x.get("file") == "/product/framework/com.google.android.dialer.support.jar"
               for x in ET.parse(core_xml).getroot().iter("library")):
        raise RuntimeError("Missing existing Dialer support library registration")
    core_ids = set()
    for part in ["arm64", "common"]:
        for apk in (core/part/"proprietary").rglob("*.apk"):
            core_ids.add(metadata(aapt, apk))
    if core_ids.intersection(a[2] for a in APPS):
        raise RuntimeError(f"Duplicate existing Google package IDs: {core_ids.intersection(a[2] for a in APPS)}")
    reference = {DIALER_CERT}
    if args.dialer_reference:
        if metadata(aapt, args.dialer_reference) != "com.google.android.dialer":
            raise RuntimeError("Reference is not Google Phone")
        if certificates(signer, args.dialer_reference, False) != reference:
            raise RuntimeError("Trusted reference does not match the pinned Google Phone signer")
    dest = root/"vendor/gm8_google_full"
    with tempfile.TemporaryDirectory(prefix=".gm8-google-full-", dir=root/"vendor") as tmp:
        stage = pathlib.Path(tmp)/"payload"
        (stage/"apks").mkdir(parents=True)
        mk = ["LOCAL_PATH := $(call my-dir)\n"]
        sums, certs = [], {}
        total = 0
        for module, rel, pkg, privileged, required in APPS:
            inp = pinned_file(source, "product/packages/"+rel)
            out = stage/"apks"/(module+".apk")
            if inp.suffix == ".gz":
                with gzip.open(inp, "rb") as i, out.open("wb") as o:
                    shutil.copyfileobj(i, o)
            else:
                shutil.copyfile(inp, out)
            actual = metadata(aapt, out)
            if actual != pkg:
                raise RuntimeError(f"{module}: expected {pkg}, got {actual}")
            certs[module] = certificates(signer, out)
            if privileged and certs[module] != reference:
                raise RuntimeError(f"Unexpected privileged Dialer signer {certs[module]}; expected pinned Google Phone signer {DIALER_CERT}")
            digest = sha(out)
            sums.append(f"{digest}  apks/{out.name}")
            total += out.stat().st_size
            print(f"{module}: {pkg}: {out.stat().st_size/1048576:.1f} MiB; signers={','.join(sorted(certs[module]))}")
            fields = [
                "include $(CLEAR_VARS)",
                f"LOCAL_MODULE := {module}",
                "LOCAL_MODULE_TAGS := optional",
                "LOCAL_MODULE_CLASS := APPS",
                "LOCAL_MODULE_SUFFIX := $(COMMON_ANDROID_PACKAGE_SUFFIX)",
                f"LOCAL_SRC_FILES := apks/{out.name}",
                "LOCAL_CERTIFICATE := PRESIGNED",
                "LOCAL_PRODUCT_MODULE := true",
                "LOCAL_DEX_PREOPT := false",
                # Copy already signed bytes instead of zipalign/uncompress/resign.
                f"LOCAL_REPLACE_PREBUILT_APK_INSTALLED := $(LOCAL_PATH)/apks/{out.name}",
            ]
            if privileged:
                fields.append("LOCAL_PRIVILEGED_MODULE := true")
            if required:
                fields.append(f"LOCAL_REQUIRED_MODULES := {required}")
            # Direct system dialer replacement and Contacts UI replacement.
            # Keep the provider, Telephony, Telecom, AOSP WebView and backup keyboard.
            overrides = {"GM8GoogleDialer": "Dialer", "GM8GoogleContacts": "Contacts Contacts2"}
            if module in overrides:
                fields.append("LOCAL_OVERRIDES_PACKAGES := "+overrides[module])
            fields.append("include $(BUILD_PREBUILT)")
            mk.append("\n".join(fields)+"\n")
        check_chrome(aapt, stage, certs)
        activity, incall = check_dialer(aapt, stage)
        write_overlay(stage, activity, incall)
        (stage/"Android.mk").write_text("\n".join(mk), encoding="utf-8")
        (stage/"gapps.mk").write_text("# Generated, opt-in GM8 Google app extension.\nDEVICE_PACKAGE_OVERLAYS += vendor/gm8_google_full/overlay\n"+"\n".join("PRODUCT_PACKAGES += "+a[0] for a in APPS)+"\n", encoding="utf-8")
        (stage/"SHA256SUMS").write_text("\n".join(sums)+"\n", encoding="utf-8")
        (stage/"SOURCE").write_text("https://github.com/RePixelExperience/vendor_gapps.git\n"+PIN+"\n", encoding="utf-8")
        if dest.exists():
            if not dest.is_dir() or {f.relative_to(dest) for f in dest.rglob("*") if f.is_file()} != {f.relative_to(stage) for f in stage.rglob("*") if f.is_file()} or any(not (dest/f.relative_to(stage)).is_file() or sha(f) != sha(dest/f.relative_to(stage)) for f in stage.rglob("*") if f.is_file()):
                raise RuntimeError(f"{dest} already exists with different contents; move it aside explicitly")
            print("Identical Google Full extension already staged.")
        else:
            stage.rename(dest)
        print(f"Staged {len(APPS)} APKs ({total/1048576:.1f} MiB) at {dest}")
        print("Signatures verified for API 30. Archive provenance and independent signer identity of every ordinary app are NOT established.")
        print("Core GApps unchanged. Google Phone is configured as the system dialer, including Telecom components; this changes the emergency dialer path. Hardware validation is mandatory before release. Run m nothing before a full build.")

if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, OSError, subprocess.CalledProcessError, ET.ParseError, ValueError) as exc:
        raise SystemExit(f"GM8 Google Full: {exc}") from exc
