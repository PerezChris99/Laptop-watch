"""Regression tests against iOS source wiring, stale schemes and permissions."""
from __future__ import annotations
from pathlib import Path
import shutil

from ops.ios_source_audit import audit, ROOT

FILES = (
    'mobile/ios/LaptopWatchMobile.xcodeproj/project.pbxproj',
    'mobile/ios/LaptopWatchMobile.xcodeproj/xcshareddata/xcschemes/LaptopWatchMobile.xcscheme',
    'mobile/ios/Podfile',
    'mobile/ios/LaptopWatchMobile/Info.plist',
    'mobile/ios/LaptopWatchMobile/PrivacyInfo.xcprivacy',
    'mobile/ios/LaptopWatchMobile/SceneDelegate.swift',
    'mobile/ios/LaptopWatchMobile/AppDelegate.swift',
    'mobile/ios/LaptopWatchMobile/Images.xcassets/AppIcon.appiconset/Contents.json',
    'mobile/ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransport.swift',
    'mobile/ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransportBridge.m',
    'mobile/ios/LaptopWatchPinnedTransport/LaptopWatchPinnedTransport.podspec',
    'mobile/scripts/prepare_ios_assets.sh',
    'mobile/scripts/verify_ios_icon.py',
    'mobile/src/App.jsx',
    'mobile/index.js',
    'mobile/package.json',
    'mobile/src/notifications/localIncident.js',
    'docs/images/app_icon.jpg',
)


def fixture(tmp_path):
    for name in FILES:
        destination = tmp_path / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / name, destination)
    return tmp_path


def test_iphone_project_has_no_source_wiring_defects():
    assert audit() == []


def test_invalid_or_nonexistent_xcode_test_target_is_detected(tmp_path):
    root = fixture(tmp_path)
    scheme = root / FILES[1]
    text = scheme.read_text()
    assert '<Testables>' in text
    text = text.replace('<Testables>', '<Testables><TestableReference skipped="NO">'
        '<BuildableReference BlueprintIdentifier="000000000000000000000000"/>'
        '</TestableReference>', 1)
    scheme.write_text(text)
    assert any('nonexistent test target' in error for error in audit(root))


def test_privacy_manifest_must_be_in_app_resources(tmp_path):
    root = fixture(tmp_path)
    project = root / FILES[0]
    project.write_text(project.read_text().replace('PrivacyInfo.xcprivacy in Resources',
                                                  'MissingPrivacyManifest'), encoding='utf-8')
    assert any('PrivacyInfo.xcprivacy in Resources' in error for error in audit(root))


def test_unprepared_app_icon_blocks_actual_distribution(tmp_path):
    root = fixture(tmp_path)
    assert audit(root) == []
    assert any('Generated 1024px iPhone icon' in error
               for error in audit(root, require_generated_icon=True))


def test_missing_explicit_local_network_permission_is_reported(tmp_path):
    root = fixture(tmp_path)
    info = root / FILES[3]
    info.write_text(info.read_text().replace('<key>NSLocalNetworkUsageDescription</key>',
                                           '<key>MissingPermissionKey</key>'), encoding='utf-8')
    assert any('NSLocalNetworkUsageDescription' in error for error in audit(root))
