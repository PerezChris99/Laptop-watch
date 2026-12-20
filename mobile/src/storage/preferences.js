// @ts-check
/** Strict allowlist and shape validation for encrypted, device-local settings. */
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const DNS_ORIGIN = /^https:\/\/[a-z0-9][a-z0-9.-]{3,218}[a-z0-9]$/i;
const SIGNED_LEASE = /^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+$/;

export const BOOLEAN_PREFERENCE_KEYS = Object.freeze([
  'owner_consent_v1',
  'background_opt_in',
  'mic_listen_opt_in',
  'push_opt_in',
  'person_auto_snapshot',
  'person_auto_record',
  'person_auto_alarm',
  'ios_incident_sounds',
]);

const BOOLEAN_KEYS = new Set(BOOLEAN_PREFERENCE_KEYS);
const SUPPORTED_KEYS = new Set([
  ...BOOLEAN_PREFERENCE_KEYS,
  'relay_https_url',
  'commercial_account',
  'commercial_billing_host',
  'commercial_signed_lease',
]);

/** @param {unknown} key @returns {key is string} */
export function isSupportedPreference(key) {
  return typeof key === 'string' && SUPPORTED_KEYS.has(key);
}

/** @param {string} value @returns {boolean} */
function isApprovedHttpsOrigin(value) {
  if (!DNS_ORIGIN.test(value)) return false;
  const host = value.slice('https://'.length);
  if (
    host.length > 253 ||
    !host.includes('.') ||
    /^[0-9.]+$/.test(host) ||
    host.toLowerCase().endsWith('.invalid')
  )
    return false;
  return host
    .split('.')
    .every(
      (label) => label.length >= 1 && label.length <= 63 && /^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?$/i.test(label),
    );
}

/**
 * Validate values before writing them to the encrypted settings table.
 * Empty values are permitted only for removable optional commercial settings.
 * @param {unknown} key
 * @param {unknown} value
 * @returns {boolean}
 */
export function isValidPreferenceValue(key, value) {
  if (!isSupportedPreference(key) || typeof value !== 'string') return false;
  if (BOOLEAN_KEYS.has(key)) return value === '0' || value === '1';

  switch (key) {
    case 'relay_https_url':
    case 'commercial_billing_host':
      return value === '' || isApprovedHttpsOrigin(value);
    case 'commercial_account':
      return value === '' || UUID.test(value);
    case 'commercial_signed_lease':
      return value === '' || (value.length <= 8192 && SIGNED_LEASE.test(value));
    default:
      return false;
  }
}
