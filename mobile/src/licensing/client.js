// @ts-check
/** Optional mobile entitlement checks. Local signed LAN features never require payment. */
import { bytesToUtf8, utf8ToBytes } from '@noble/hashes/utils';
import { sha256 } from '@noble/hashes/sha256';
import { toByteArray } from 'base64-js';
import { b64url, secureRandom16, publicKey, sign, verify } from '../crypto/protocol.js';
import { getPreference, setPreference } from '../storage/db.js';
import { normalizedRelayUrl } from '../net/signedRelay.js';
import { verifySignedLease, LicenseUnavailable, validateCustomerPortalUrl } from './claims.js';
import { TRUSTED_ISSUER_PUBLIC_KEY_B64URL } from './trust.js';

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const PRICE = /^pri_[a-z0-9]{26}$/;
export const normalizeBillingUrl = normalizedRelayUrl;

function decode(value) {
  if (typeof value !== 'string' || value.length > 6144 || !/^[A-Za-z0-9_-]+$/.test(value))
    throw new LicenseUnavailable('Invalid base64url');
  const out = toByteArray(
    value.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (value.length % 4)) % 4),
  );
  if (b64url(out) !== value) throw new LicenseUnavailable('Noncanonical encoding');
  return out;
}
function identity(paired, accountId) {
  if (
    !paired?.approved ||
    !UUID.test(accountId) ||
    !UUID.test(paired.deviceId) ||
    !(paired.privateSeed instanceof Uint8Array) ||
    paired.privateSeed.length !== 32
  )
    throw new LicenseUnavailable('Approved phone and assigned account required');
}
export function verifyMobileLease(token, accountId, deviceId, now = Math.floor(Date.now() / 1000)) {
  return verifySignedLease(
    token,
    TRUSTED_ISSUER_PUBLIC_KEY_B64URL,
    accountId,
    deviceId,
    { decode, utf8: bytesToUtf8, verify },
    now,
  );
}
async function post(url, path, payload) {
  if (
    ![
      '/v1/accounts/enroll',
      '/v1/accounts/register',
      '/v1/accounts/verify-email',
      '/v1/accounts/recover',
      '/v1/accounts/complete-recovery',
      '/v1/licenses/lease',
      '/v1/billing/checkout-ticket',
      '/v1/billing/portal',
      '/v1/accounts/close',
    ].includes(path)
  )
    throw new LicenseUnavailable('Unsupported billing operation');
  const base = normalizeBillingUrl(url);
  const body = JSON.stringify(payload);
  if (body.length > 4096) throw new LicenseUnavailable('Billing request too large');
  const ctrl = new AbortController(),
    timer = setTimeout(() => ctrl.abort(), 10000);
  try {
    const result = await fetch(base + path, {
      method: 'POST',
      redirect: 'error',
      cache: 'no-store',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body,
      signal: ctrl.signal,
    });
    if (!result.ok || result.redirected || !result.url?.startsWith(base + path))
      throw new Error('Service rejected request');
    const value = await result.text();
    if (value.length > 65536) throw new Error('Response too large');
    const parsed = JSON.parse(value);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) throw new Error('Invalid response');
    return parsed;
  } catch (_) {
    throw new LicenseUnavailable('Billing service unavailable or untrusted');
  } finally {
    clearTimeout(timer);
  }
}
function proof(paired, accountId, operation, priceId) {
  identity(paired, accountId);
  if (
    !['LICENSE', 'PORTAL', 'CHECKOUT', 'ACCOUNT-CLOSE'].includes(operation) ||
    (operation === 'CHECKOUT' && !PRICE.test(priceId))
  )
    throw new LicenseUnavailable('Invalid billing operation');
  const timestamp = Math.floor(Date.now() / 1000),
    nonce = b64url(secureRandom16());
  const transcript =
    'LW-' +
    operation +
    '-1\n' +
    accountId +
    '\n' +
    paired.deviceId +
    '\n' +
    (operation === 'CHECKOUT' ? priceId + '\n' : '') +
    timestamp +
    '\n' +
    nonce +
    '\n';
  const data = {
    account_id: accountId,
    device_id: paired.deviceId,
    timestamp,
    nonce,
    signature: b64url(sign(paired.privateSeed, utf8ToBytes(transcript))),
  };
  if (operation === 'CHECKOUT') data.price_id = priceId;
  return data;
}
function sha256Hex(value) {
  return Array.from(sha256(utf8ToBytes(value)), (x) => x.toString(16).padStart(2, '0')).join('');
}

/** Start self-service registration. Verification is sent to the address, never returned by the API. */
export async function registerCustomerAccount(email, billingUrl) {
  if (
    typeof email !== 'string' ||
    !/^[^\s@<>]{1,64}@[^\s@<>]{1,189}\.[^\s@<>]{2,63}$/.test(email.trim())
  ) {
    throw new LicenseUnavailable('Enter a valid email address');
  }
  const response = await post(billingUrl, '/v1/accounts/register', { email: email.trim() });
  if (response.accepted !== true) throw new LicenseUnavailable('Registration request was not accepted');
  return response;
}

/** Verify a one-time email token and receive the initial enrollment invite and offline recovery code. */
export async function verifyCustomerEmail(token, billingUrl) {
  if (typeof token !== 'string' || token.length < 40 || token.length > 128) {
    throw new LicenseUnavailable('Invalid email verification token');
  }
  const response = await post(billingUrl, '/v1/accounts/verify-email', { token: token.trim() });
  if (
    !UUID.test(response.account_id) ||
    typeof response.invite_code !== 'string' ||
    typeof response.recovery_code !== 'string' ||
    response.invite_expires_in_seconds !== 900
  ) {
    throw new LicenseUnavailable('Email verification response is invalid');
  }
  return response;
}

/** Request an email challenge for account recovery; response does not reveal whether the email exists. */
export async function requestAccountRecovery(email, billingUrl) {
  if (
    typeof email !== 'string' ||
    !/^[^\s@<>]{1,64}@[^^\s@<>]{1,189}\.[^\s@<>]{2,63}$/.test(email.trim())
  ) {
    throw new LicenseUnavailable('Enter a valid email address');
  }
  const response = await post(billingUrl, '/v1/accounts/recover', { email: email.trim() });
  if (response.accepted !== true) throw new LicenseUnavailable('Recovery request was not accepted');
  return response;
}

/** Recover a registered account with email access, an offline code and a new device key. */
export async function recoverCommercialAccount(
  paired,
  accountId,
  billingUrl,
  emailToken,
  recoveryCode,
) {
  identity(paired, accountId);
  if (typeof emailToken !== 'string' || typeof recoveryCode !== 'string') {
    throw new LicenseUnavailable('Email token and offline recovery code are required');
  }
  const timestamp = Math.floor(Date.now() / 1000);
  const nonce = b64url(secureRandom16());
  const pub = b64url(publicKey(paired.privateSeed));
  const transcript =
    'LW-RECOVER-1\\n' +
    accountId +
    '\\n' +
    paired.deviceId +
    '\\n' +
    pub +
    '\\n' +
    timestamp +
    '\\n' +
    nonce +
    '\\n' +
    sha256Hex(emailToken.trim()) +
    '\\n' +
    sha256Hex(recoveryCode.trim()) +
    '\\n';
  const response = await post(billingUrl, '/v1/accounts/complete-recovery', {
    account_id: accountId,
    device_id: paired.deviceId,
    public_key: pub,
    email_token: emailToken.trim(),
    recovery_code: recoveryCode.trim(),
    timestamp,
    nonce,
    signature: b64url(sign(paired.privateSeed, utf8ToBytes(transcript))),
  });
  if (
    response.recovered !== true ||
    response.revoked_previous_devices !== true ||
    typeof response.recovery_code !== 'string'
  ) {
    throw new LicenseUnavailable('Account recovery was not confirmed');
  }
  return response.recovery_code;
}

export async function enrollCommercialDevice(paired, accountId, billingUrl, invitation) {
  identity(paired, accountId);
  if (typeof invitation !== 'string' || invitation.length < 24 || invitation.length > 2048)
    throw new LicenseUnavailable('Invalid enrollment invitation');
  const pub = b64url(publicKey(paired.privateSeed)),
    timestamp = Math.floor(Date.now() / 1000);
  const nonce = b64url(secureRandom16());
  const digest = Array.from(sha256(utf8ToBytes(invitation)), (x) => x.toString(16).padStart(2, '0')).join('');
  const transcript =
    'LW-ENROLL-1\n' +
    accountId +
    '\n' +
    paired.deviceId +
    '\n' +
    pub +
    '\n' +
    timestamp +
    '\n' +
    nonce +
    '\n' +
    digest +
    '\n';
  const result = await post(billingUrl, '/v1/accounts/enroll', {
    account_id: accountId,
    device_id: paired.deviceId,
    public_key: pub,
    invite_code: invitation,
    timestamp,
    nonce,
    signature: b64url(sign(paired.privateSeed, utf8ToBytes(transcript))),
  });
  if (result.enrolled !== true) throw new LicenseUnavailable('Enrollment denied');
}
export async function cachedCommercialLease(paired, accountId) {
  if (!paired?.approved || !UUID.test(accountId) || !TRUSTED_ISSUER_PUBLIC_KEY_B64URL) return null;
  try {
    return verifyMobileLease(await getPreference('commercial_signed_lease'), accountId, paired.deviceId);
  } catch (_) {
    return null;
  }
}
export async function refreshCommercialLease(paired, accountId, billingUrl) {
  if (!TRUSTED_ISSUER_PUBLIC_KEY_B64URL)
    throw new LicenseUnavailable('Commercial license issuer not provisioned in this build');
  const reply = await post(billingUrl, '/v1/licenses/lease', proof(paired, accountId, 'LICENSE'));
  const claims = verifyMobileLease(reply.license, accountId, paired.deviceId);
  await setPreference('commercial_signed_lease', reply.license);
  return claims;
}
/** Close a paid account using a signed, explicit account-ID confirmation.
 * The backend records closure even if Paddle is offline; it returns the
 * outstanding cancellation status rather than falsely claiming success.
 */
export async function closeCommercialAccount(paired, accountId, billingUrl, confirmation) {
  identity(paired, accountId);
  if (confirmation !== accountId) throw new LicenseUnavailable('Account closure confirmation mismatch');
  const payload = { ...proof(paired, accountId, 'ACCOUNT-CLOSE'), confirm_account_id: accountId };
  const response = await post(billingUrl, '/v1/accounts/close', payload);
  if (
    !['closed', 'already_closed'].includes(response.result) ||
    typeof response.provider_cancellation_required !== 'boolean' ||
    !Number.isSafeInteger(response.cancellation_pending_count) ||
    response.cancellation_pending_count < 0
  )
    throw new LicenseUnavailable('Account closure not confirmed');
  await forgetCommercialLicense();
  return response;
}

export async function forgetCommercialLicense() {
  await setPreference('commercial_signed_lease', '');
  await setPreference('commercial_account', '');
  await setPreference('commercial_billing_host', '');
}

/** Request a fresh provider-hosted portal for invoices, payment methods and cancellation. */
export async function customerPortalUrl(paired, accountId, billingUrl) {
  const response = await post(billingUrl, '/v1/billing/portal', proof(paired, accountId, 'PORTAL'));
  return validateCustomerPortalUrl(response.url);
}
