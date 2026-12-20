// Source-level iPhone parity checks; real xcodebuild and handset testing remain required.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

test('iPhone owner interface separates iOS alerts from Android-only services', () => {
  const app = read('../src/App.jsx');
  assert.match(app, /Platform\\.OS === 'android'[\\s\\S]{0,160}<SecondaryButton/);
  assert.match(app, /backgroundOptIn[\\s\\S]{0,160}Turn off background paired connection/);
  assert.match(app, /Platform\.OS === 'ios' && <>/);
  assert.match(app, /iosIncidentSounds/);
  assert.match(app, /incidentBaselineReady\.current/);
  assert.match(app, /signalFreshIncidents\(result\.events\)/);
  assert.match(app, /signalFreshIncidents\(remoteEvents\.events\)/);
  assert.match(app, /notifyVerifiedIncident/);
  assert.match(app, /refreshInFlight\.current/);
  assert.match(app, /lastNotifiedIncident\.current/);
});

test('iPhone local alert native bridge is explicitly owner opt-in and generic', () => {
  const swift = read('../ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransport.swift');
  const bridge = read('../ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransportBridge.m');
  const appDelegate = read('../ios/LaptopWatchMobile/AppDelegate.swift');
  assert.match(swift, /@objc\(notifyVerifiedIncident:resolver:rejecter:\)/);
  assert.match(swift, /getNotificationSettings/);
  assert.match(swift, /settings\.authorizationStatus == \.authorized/);
  assert.match(swift, /A new verified event was reported by your paired laptop/);
  assert.match(bridge, /RCT_EXTERN_METHOD\(notifyVerifiedIncident/);
  assert.match(appDelegate, /UNUserNotificationCenterDelegate/);
  assert.doesNotMatch(appDelegate, /requestAuthorization|registerForRemoteNotifications/);
});

test('React Native iPhone entry uses safe area and branded icon preparation', () => {
  assert.match(read('../index.js'), /SafeAreaProvider/);
  assert.match(read('../package.json'), /"preios": "sh scripts\/prepare_ios_assets\.sh"/);
  assert.match(read('../ios/LaptopWatchMobile/Images.xcassets/AppIcon.appiconset/Contents.json'),
    /AppIcon-1024\.png/);
});
