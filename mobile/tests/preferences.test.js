import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { isSupportedPreference, isValidPreferenceValue } from '../src/storage/preferences.js';

const validAccount = 'aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa';
const validOrigin = 'https://billing.example.com';
const validLease = 'eyJ2IjoxfQ.c2lnbmF0dXJl';

test('all preference keys read or written by application code are allowlisted', () => {
  const root = fileURLToPath(new URL('../src/', import.meta.url));
  const collect = (directory) => {
    const items = [];
    for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
      const absolute = path.join(directory, entry.name);
      if (entry.isDirectory()) items.push(...collect(absolute));
      else if (/\.(?:js|jsx)$/.test(entry.name)) items.push(absolute);
    }
    return items;
  };
  const sources = collect(root);
  const used = new Set();
  for (const source of sources) {
    const content = fs.readFileSync(source, 'utf8');
    for (const match of content.matchAll(/(?:getPreference|setPreference)\(\s*'([^']+)'/g)) {
      used.add(match[1]);
    }
  }
  assert.ok(used.size > 0);
  for (const key of used) assert.equal(isSupportedPreference(key), true, `unregistered preference: ${key}`);
});

test('boolean preferences accept only explicit 0 or 1 values', () => {
  for (const key of ['owner_consent_v1','background_opt_in','mic_listen_opt_in','push_opt_in',
    'person_auto_snapshot','person_auto_record','person_auto_alarm','ios_incident_sounds']) {
    assert.equal(isValidPreferenceValue(key, '0'), true);
    assert.equal(isValidPreferenceValue(key, '1'), true);
    assert.equal(isValidPreferenceValue(key, ''), false);
    assert.equal(isValidPreferenceValue(key, 'true'), false);
  }
});

test('relay and billing host settings accept only normalized approved HTTPS DNS origins', () => {
  for (const key of ['relay_https_url','commercial_billing_host']) {
    assert.equal(isValidPreferenceValue(key, ''), true);
    assert.equal(isValidPreferenceValue(key, validOrigin), true);
    for (const value of ['http://billing.example.com','https://billing.example.com/path',
      'https://user:pass@billing.example.com','https://billing.example.com:8443',
      'https://127.0.0.1','https://billing.example.invalid',
      'https://billing..example.com','https://-billing.example.com',
      'https://billing-.example.com']) {
      assert.equal(isValidPreferenceValue(key, value), false, `${key} accepted ${value}`);
    }
  }
});

test('commercial account and signed lease settings are bounded and validated', () => {
  assert.equal(isValidPreferenceValue('commercial_account', ''), true);
  assert.equal(isValidPreferenceValue('commercial_account', validAccount), true);
  assert.equal(isValidPreferenceValue('commercial_account', validAccount.toUpperCase()), false);
  assert.equal(isValidPreferenceValue('commercial_account', 'not-a-uuid'), false);
  assert.equal(isValidPreferenceValue('commercial_signed_lease', ''), true);
  assert.equal(isValidPreferenceValue('commercial_signed_lease', validLease), true);
  assert.equal(isValidPreferenceValue('commercial_signed_lease', 'not-a-lease'), false);
  assert.equal(isValidPreferenceValue('commercial_signed_lease', 'a'.repeat(8193)), false);
});

test('unknown preferences and non-string values fail closed', () => {
  assert.equal(isSupportedPreference('__proto__'), false);
  assert.equal(isSupportedPreference('unreviewed_setting'), false);
  assert.equal(isValidPreferenceValue('owner_consent_v1', true), false);
  assert.equal(isValidPreferenceValue('commercial_account', null), false);
});
