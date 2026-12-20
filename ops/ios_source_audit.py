"""Strict static iPhone installability source checks before Xcode runs.

Validates native project wiring, plist security, React Native bridge naming,
asset generation and Xcode test scheme. Passing never implies an installed
native application, simulator run or App Store approval.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import plistlib
import re
import subprocess
import sys
from xml.parsers.expat import ExpatError
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]


def audit(root: Path = ROOT, *, require_generated_icon: bool = False) -> list[str]:
    errors: list[str] = []

    def load(path: str) -> str:
        try:
            return (root / path).read_text(encoding='utf-8')
        except (OSError, UnicodeError):
            errors.append(f'Missing or unreadable iOS source: {path}')
            return ''

    def required(text: str, token: str, file: str) -> None:
        if token not in text:
            errors.append(f'{file}: missing {token}')

    native = 'mobile/ios/LaptopWatchMobile/'
    project = load('mobile/ios/LaptopWatchMobile.xcodeproj/project.pbxproj')
    scheme = load('mobile/ios/LaptopWatchMobile.xcodeproj/xcshareddata/xcschemes/LaptopWatchMobile.xcscheme')
    podfile = load('mobile/ios/Podfile')
    info_text = load(native + 'Info.plist')
    manifest = load(native + 'PrivacyInfo.xcprivacy')
    scene = load(native + 'SceneDelegate.swift')
    delegate = load(native + 'AppDelegate.swift')
    swift = load('mobile/ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransport.swift')
    bridge = load('mobile/ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransportBridge.m')
    podspec = load('mobile/ios/LaptopWatchPinnedTransport/LaptopWatchPinnedTransport.podspec')
    icon_text = load(native + 'Images.xcassets/AppIcon.appiconset/Contents.json')
    shell = load('mobile/scripts/prepare_ios_assets.sh')
    verify_script = load('mobile/scripts/verify_ios_icon.py')
    app = load('mobile/src/App.jsx')
    index = load('mobile/index.js')
    package_file = load('mobile/package.json')
    local_notifications = load('mobile/src/notifications/localIncident.js')
    launch_storyboard = load(native + 'LaunchScreen.storyboard')

    # Catch launch-screen defects before the native Xcode build. A storyboard
    # is an Interface Builder document, not just arbitrary well-formed XML.
    try:
        launch = ET.fromstring(launch_storyboard)
        if launch.tag != 'document' or launch.get('launchScreen') != 'YES':
            errors.append('LaunchScreen.storyboard is not marked as a launch-screen document')
        object_ids = [
            element.get('id') for element in launch.iter()
            if isinstance(element.tag, str) and element.get('id')
        ]
        seen: set[str] = set()
        duplicates = sorted({value for value in object_ids
                             if value in seen or seen.add(value)})
        if duplicates:
            errors.append('LaunchScreen.storyboard contains duplicate object IDs')
        controllers = {
            element.get('id') for element in launch.iter('viewController')
            if element.get('id')
        }
        initial_controller = launch.get('initialViewController')
        if not initial_controller or initial_controller not in controllers:
            errors.append('LaunchScreen.storyboard references a missing initial view controller')
        if not launch.findall('.//viewController/view'):
            errors.append('LaunchScreen.storyboard has no root view')
        known_ids = set(object_ids)
        for constraint in launch.iter('constraint'):
            for attribute in ('firstItem', 'secondItem'):
                target = constraint.get(attribute)
                if target and target not in known_ids:
                    errors.append('LaunchScreen.storyboard contains a dangling constraint reference')
                    break
    except ET.ParseError:
        errors.append('Invalid LaunchScreen.storyboard XML')

    try:
        info = plistlib.loads(info_text.encode('utf-8'))
        ats = info['NSAppTransportSecurity']
        if ats.get('NSAllowsArbitraryLoads') is not False:
            errors.append('iOS ATS must never allow arbitrary plaintext networking')
        if ats.get('NSAllowsLocalNetworking') is not True:
            errors.append('Pinned LAN HTTPS connectivity is not permitted by Info.plist')
        for key in ('NSCameraUsageDescription', 'NSMicrophoneUsageDescription',
                    'NSLocalNetworkUsageDescription'):
            if not isinstance(info.get(key), str) or not info[key].strip():
                errors.append(f'Missing user-visible iOS permission reason: {key}')
        if 'UIApplicationSceneManifest' not in info:
            errors.append('Missing SceneDelegate lifecycle declaration')
        if info.get('CFBundleDisplayName') != 'LaptopWatch':
            errors.append('Incorrect iPhone home-screen display name')
    except (ValueError, KeyError, TypeError, ExpatError):
        errors.append('Invalid iOS Info.plist XML or required security keys')

    try:
        privacy = plistlib.loads(manifest.encode('utf-8'))
        if privacy.get('NSPrivacyTracking') is not False or (
                not isinstance(privacy.get('NSPrivacyAccessedAPITypes'), list)):
            errors.append('Incomplete iOS privacy manifest structure')
    except (ValueError, TypeError, ExpatError):
        errors.append('Invalid iOS privacy manifest')
    required(project, 'PrivacyInfo.xcprivacy in Resources', 'project.pbxproj')
    required(project, 'IPHONEOS_DEPLOYMENT_TARGET = 15.1', 'project.pbxproj')
    required(project, 'ASSETCATALOG_COMPILER_APPICON_NAME = AppIcon', 'project.pbxproj')
    for name in ('AppDelegate.swift in Sources', 'SceneDelegate.swift in Sources'):
        required(project, name, 'project.pbxproj')

    try:
        x = ET.fromstring(scheme)
        for test in x.findall('.//TestableReference/BuildableReference'):
            target = test.get('BlueprintIdentifier', '')
            if not target or not re.search(
                    re.escape(target) + r'.*?\{\s*isa = PBXNativeTarget;', project, re.DOTALL):
                errors.append('Xcode scheme references a nonexistent test target')
    except ET.ParseError:
        errors.append('Invalid Xcode scheme XML')

    try:
        icon = json.loads(icon_text)
        images = icon.get('images')
        if not isinstance(images, list) or not any(
            i.get('filename') == 'AppIcon-1024.png' and
            i.get('size') == '1024x1024' and i.get('idiom') == 'universal'
            for i in images if isinstance(i, dict)
        ):
            errors.append('Missing 1024px universal iPhone icon asset declaration')
    except (ValueError, TypeError):
        errors.append('Invalid app icon asset manifest')
    if not (root / 'docs/images/app_icon.jpg').is_file():
        errors.append('Original tracked LaptopWatch icon artwork missing')
    for token in ('sips', 'AppIcon-1024.png', 'verify_ios_icon.py'):
        required(shell, token, 'prepare_ios_assets.sh')
    if 'Prepare iOS AppIcon' in project or 'prepare_ios_assets.sh' in project:
        errors.append('iOS icon must be generated before Xcode asset compilation, not by a cyclic build phase')
    required(verify_script, '1024', 'verify_ios_icon.py')
    if require_generated_icon:
        target = root / native / 'Images.xcassets/AppIcon.appiconset/AppIcon-1024.png'
        if not target.is_file():
            errors.append('Generated 1024px iPhone icon is missing or invalid')
        else:
            try:
                result = subprocess.run([sys.executable,
                    str(root / 'mobile/scripts/verify_ios_icon.py'), str(target)],
                    timeout=15, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if result.returncode:
                    errors.append('Generated iPhone icon is invalid (dimensions, CRC or alpha)')
            except (OSError, subprocess.TimeoutExpired):
                errors.append('Generated 1024px iPhone icon validation unavailable')

    for token in ('use_react_native!', 'use_native_modules!',
                  "pod 'LaptopWatchPinnedTransport'"):
        required(podfile, token, 'Podfile')
    for token in ('RCTReactNativeFactory', 'LaptopWatchMobile', 'RCTBundleURLProvider'):
        required(scene, token, 'SceneDelegate.swift')
    required(delegate, 'UNUserNotificationCenterDelegate', 'AppDelegate.swift')
    for token in ('URLSession', 'SecTrustEvaluateWithError', 'SHA256.hash',
                  'notifyVerifiedIncident'):
        required(swift, token, 'LaptopWatchPinnedTransport.swift')
    for token in ('sendPinned', 'downloadPinned', 'notifyVerifiedIncident'):
        required(bridge, token, 'LaptopWatchPinnedTransportBridge.m')
    required(podspec, "s.dependency 'React-Core'", 'native podspec')
    required(index, 'SafeAreaProvider', 'mobile/index.js')
    required(app, "Platform.OS === 'ios'", 'mobile/src/App.jsx')
    required(local_notifications, 'AppState.currentState', 'localIncident.js')

    try:
        package = json.loads(package_file)
        if package['scripts'].get('preios') != 'sh scripts/prepare_ios_assets.sh':
            errors.append('npm run ios does not prepare branded app icons')
        if package['dependencies']['react-native'] != '0.88.1':
            errors.append('React Native version changed; iOS compatibility requires re-audit')
    except (ValueError, KeyError, TypeError):
        errors.append('Invalid mobile manifest or icon lifecycle')
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--require-generated-icon', action='store_true')
    opts = parser.parse_args()
    failures = audit(require_generated_icon=opts.require_generated_icon)
    for failure in failures:
        print('FAIL:', failure, file=sys.stderr)
    if failures:
        print(f'iOS source audit blocked: {len(failures)} issue(s)', file=sys.stderr)
        return 1
    print('PASS: iOS source, native bridge, permissions, assets, and Xcode scheme. '
          'This was NOT a compiled or installed app test.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
