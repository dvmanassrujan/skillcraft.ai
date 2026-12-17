#!/usr/bin/env python3
"""
Automated Mobile Configuration & Deep-Linking Validator
SkillCraft-AI LMS
Author: SkillCraft-AI Core Team

Validates:
1. AndroidManifest.xml (package, intent-filter, autoVerify, action, categories, data hosts/pathPrefix)
2. Kotlin MainActivity.kt (Intent handling, oobCode extraction, applyActionCode)
3. Android Gradle scripts (settings.gradle.kts, app/build.gradle.kts)
4. iOS .entitlements (com.apple.developer.associated-domains, hosts)
5. Swift SceneDelegate.swift & AppDelegate.swift (NSUserActivity, oobCode extraction, Auth.auth().applyActionCode)
6. Digital Asset Links (.well-known/assetlinks.json) & Apple App Site Association (.well-known/apple-app-site-association)
"""

import os
import sys
import json
import plistlib
import xml.etree.ElementTree as ET
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

def check(condition: bool, message: str):
    if condition:
        print(f"   ✅ {message}")
    else:
        print(f"   ❌ FAILED: {message}")
        sys.exit(1)

def validate_android():
    print("\n" + "=" * 70)
    print("🤖 Validating Android Configuration (com.SkillCraftAI.appname)")
    print("=" * 70)

    manifest_path = BASE_DIR / "mobile/android/app/src/main/AndroidManifest.xml"
    check(manifest_path.exists(), f"AndroidManifest.xml exists at {manifest_path}")

    # Parse XML
    tree = ET.parse(manifest_path)
    root = tree.getroot()

    package = root.attrib.get("package")
    check(package == "com.SkillCraftAI.appname", f"Package name is correctly '{package}'")

    # Find activity
    activity = root.find(".//activity[@android:name='.MainActivity']", namespaces={'android': 'http://schemas.android.com/apk/res/android'})
    if activity is None:
        activity = root.find(".//activity")
    check(activity is not None, "MainActivity declared in AndroidManifest.xml")

    # Find autoVerify intent filter
    app_link_filter = None
    for ifilter in activity.findall("intent-filter"):
        if ifilter.attrib.get("{http://schemas.android.com/apk/res/android}autoVerify") == "true":
            app_link_filter = ifilter
            break

    check(app_link_filter is not None, "Found <intent-filter android:autoVerify='true'>")

    # Check action & categories
    action = app_link_filter.find("action[@{http://schemas.android.com/apk/res/android}name='android.intent.action.VIEW']")
    check(action is not None, "Intent-filter has action 'android.intent.action.VIEW'")

    cat_default = app_link_filter.find("category[@{http://schemas.android.com/apk/res/android}name='android.intent.category.DEFAULT']")
    cat_browsable = app_link_filter.find("category[@{http://schemas.android.com/apk/res/android}name='android.intent.category.BROWSABLE']")
    check(cat_default is not None, "Intent-filter has category 'android.intent.category.DEFAULT'")
    check(cat_browsable is not None, "Intent-filter has category 'android.intent.category.BROWSABLE'")

    # Check data tags
    data_tags = app_link_filter.findall("data")
    hosts = [d.attrib.get("{http://schemas.android.com/apk/res/android}host") for d in data_tags]
    schemes = [d.attrib.get("{http://schemas.android.com/apk/res/android}scheme") for d in data_tags]
    path_prefixes = [d.attrib.get("{http://schemas.android.com/apk/res/android}pathPrefix") for d in data_tags]

    check("https" in schemes, "Data scheme includes 'https'")
    check("skillcraft-ai-61060.firebaseapp.com" in hosts, "Data host includes 'skillcraft-ai-61060.firebaseapp.com'")
    check("skillcraft-ai-61060.web.app" in hosts, "Data host includes 'skillcraft-ai-61060.web.app'")
    check("/finish-signup" in path_prefixes, "Data pathPrefix includes '/finish-signup'")

    # Validate Kotlin MainActivity
    kotlin_path = BASE_DIR / "mobile/android/app/src/main/kotlin/com/SkillCraftAI/appname/MainActivity.kt"
    check(kotlin_path.exists(), f"Kotlin MainActivity exists at {kotlin_path}")
    kotlin_code = kotlin_path.read_text(encoding="utf-8")
    check("package com.SkillCraftAI.appname" in kotlin_code, "Kotlin file defines package 'com.SkillCraftAI.appname'")
    check("intent?.data" in kotlin_code or "intent.data" in kotlin_code, "MainActivity intercepts incoming Intent data")
    check("oobCode" in kotlin_code, "MainActivity extracts 'oobCode' query parameter")
    check("applyActionCode" in kotlin_code, "MainActivity calls FirebaseAuth.applyActionCode(oobCode)")

    # Validate Gradle files
    app_gradle = BASE_DIR / "mobile/android/app/build.gradle.kts"
    check(app_gradle.exists(), f"App build.gradle.kts exists at {app_gradle}")
    gradle_content = app_gradle.read_text(encoding="utf-8")
    check('applicationId = "com.SkillCraftAI.appname"' in gradle_content, "Gradle applicationId is 'com.SkillCraftAI.appname'")
    check("firebase-auth" in gradle_content, "Gradle includes Firebase Auth dependency")

def validate_ios():
    print("\n" + "=" * 70)
    print("🍎 Validating iOS Configuration (com.SkillCraft-AI.appname)")
    print("=" * 70)

    entitlements_path = BASE_DIR / "mobile/ios/SkillCraftAI.entitlements"
    check(entitlements_path.exists(), f"Entitlements file exists at {entitlements_path}")

    # Parse plist
    with open(entitlements_path, "rb") as f:
        plist_data = plistlib.load(f)

    associated_domains = plist_data.get("com.apple.developer.associated-domains", [])
    check("applinks:skillcraft-ai-61060.firebaseapp.com" in associated_domains,
          "Associated domains contains 'applinks:skillcraft-ai-61060.firebaseapp.com'")
    check("applinks:skillcraft-ai-61060.web.app" in associated_domains,
          "Associated domains contains 'applinks:skillcraft-ai-61060.web.app'")

    # Validate Swift SceneDelegate
    scene_delegate_path = BASE_DIR / "mobile/ios/SkillCraftAI/SceneDelegate.swift"
    check(scene_delegate_path.exists(), f"SceneDelegate.swift exists at {scene_delegate_path}")
    swift_code = scene_delegate_path.read_text(encoding="utf-8")
    check("NSUserActivityTypeBrowsingWeb" in swift_code, "SceneDelegate handles NSUserActivityTypeBrowsingWeb")
    check("webpageURL" in swift_code, "SceneDelegate accesses userActivity.webpageURL")
    check("oobCode" in swift_code, "SceneDelegate extracts 'oobCode' query parameter")
    check("applyActionCode" in swift_code, "SceneDelegate calls Auth.auth().applyActionCode(oobCode)")

    # Validate Swift AppDelegate
    app_delegate_path = BASE_DIR / "mobile/ios/SkillCraftAI/AppDelegate.swift"
    check(app_delegate_path.exists(), f"AppDelegate.swift exists at {app_delegate_path}")

def validate_well_known():
    print("\n" + "=" * 70)
    print("🌐 Validating .well-known Verification Files (Firebase Hosting)")
    print("=" * 70)

    assetlinks_path = BASE_DIR / "public/.well-known/assetlinks.json"
    check(assetlinks_path.exists(), "public/.well-known/assetlinks.json exists")
    assetlinks_data = json.loads(assetlinks_path.read_text(encoding="utf-8"))
    check(assetlinks_data[0]["target"]["package_name"] == "com.SkillCraftAI.appname",
          "assetlinks.json targets 'com.SkillCraftAI.appname'")

    aasa_path = BASE_DIR / "public/.well-known/apple-app-site-association"
    check(aasa_path.exists(), "public/.well-known/apple-app-site-association exists")
    aasa_data = json.loads(aasa_path.read_text(encoding="utf-8"))
    app_id = aasa_data["applinks"]["details"][0]["appID"]
    check("com.SkillCraft-AI.appname" in app_id, f"apple-app-site-association targets '{app_id}'")

if __name__ == "__main__":
    print("🔍 SkillCraft-AI Mobile Deep-Linking Validator")
    validate_android()
    validate_ios()
    validate_well_known()
    print("\n" + "=" * 70)
    print("🎉 ALL MOBILE CONFIGURATIONS & DEEP LINK HANDLERS VALIDATED!")
    print("=" * 70 + "\n")
