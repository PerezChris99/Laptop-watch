import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const read = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

test('Android stores evidence as interoperable authenticated ciphertext', () => {
  const vault = read('../android/app/src/main/java/com/kc/laptopwatch/LaptopWatchEvidenceVault.kt');
  const transport = read('../android/app/src/main/java/com/kc/laptopwatch/LaptopWatchEvidenceModule.kt');
  const management = read('../android/app/src/main/java/com/kc/laptopwatch/LaptopWatchEvidenceManagement.kt');
  const application = read('../android/app/src/main/java/com/kc/laptopwatch/mobile/MainApplication.kt');
  assert.match(vault, /AndroidKeyStore/);
  assert.match(vault, /AES\/GCM\/NoPadding/);
  assert.match(vault, /LWEV1/);
  assert.match(vault, /encryptStream/);
  assert.match(vault, /decryptToTemp/);
  assert.match(vault, /MessageDigest\.getInstance\("SHA-256"\)/);
  assert.match(vault, /destroyKey\(\)/);
  assert.match(vault, /reapPendingDownloads\(directory, force = true\)/);
  assert.match(vault, /reapPendingDownloads\(oldDirectory, force = true\)/);
  assert.match(transport, /noBackupFilesDir/);
  assert.match(transport, /LaptopWatchEvidenceVault\.encryptStream/);
  assert.match(transport, /LaptopWatchEvidenceVault\.openLocal/);
  assert.match(transport, /migrateLegacy/);
  assert.match(management, /LaptopWatchEvidenceVault\.openLocal/);
  assert.match(management, /LaptopWatchEvidenceVault\.deleteLocal/);
  assert.match(management, /LaptopWatchEvidenceVault\.deleteAllLocal/);
  assert.match(application, /LaptopWatchEvidencePackage\(\)/);
  assert.match(application, /LaptopWatchEvidenceManagementPackage\(\)/);
  assert.match(management, /migrateLegacy/);
});

test('iOS evidence uses Keychain-backed authenticated vault and protected previews', () => {
  const swift = read('../ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransport.swift');
  const bridge = read('../ios/LaptopWatchPinnedTransport/Sources/LaptopWatchPinnedTransportBridge.m');
  const js = read('../src/net/evidence.js');
  assert.match(swift, /kSecAttrAccessibleWhenUnlockedThisDeviceOnly/);
  assert.match(swift, /AES\.GCM\.seal/);
  assert.match(swift, /AES\.GCM\.open/);
  assert.match(swift, /static let magic = Data\("LWEV1"\.utf8\)/);
  assert.match(swift, /static func migrateLegacy\(\)/);
  assert.match(swift, /SHA256\.hash/);
  assert.match(swift, /FileProtectionType\.complete/);
  assert.match(swift, /SecItemDelete/);
  assert.match(swift, /reapPendingDownloads\(root: root, force: true\)/);
  assert.doesNotMatch(swift, /\\\\\(/);
  assert.match(swift, /@objc\(openLocal:resolver:rejecter:\)/);
  assert.match(swift, /@objc\(closePreview:id:resolver:rejecter:\)/);
  assert.match(bridge, /RCT_EXTERN_METHOD\(closePreview:/);
  assert.match(js, /export async function closeEvidencePreview/);
  assert.match(js, /native\.closePreview\(item\.kind, item\.id\)/);
});

test('app closes plaintext preview when evidence selection changes or screen closes', () => {
  const app = read('../src/App.jsx');
  assert.match(app, /closeEvidencePreview\(current\)\.catch/);
  assert.match(app, /if \(tab !== 'Evidence' && selectedMedia\) setSelectedMedia\(null\)/);
  assert.match(app, /state !== 'active' && selectedMedia/);
  assert.match(app, /await closeEvidencePreview\(selectedMedia\)/);
});
