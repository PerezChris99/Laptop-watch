// @ts-check
/** iOS local sound hints only for newly verified signed incident responses.
 * Never queue actions, request permissions implicitly or expose PII in alerts.
 */
import { AppState, NativeModules, Platform } from 'react-native';

/** @returns {boolean} */
export function iosIncidentAlertsAvailable() {
  return (
    Platform.OS === 'ios' &&
    typeof NativeModules.LaptopWatchPinnedTransport?.notifyVerifiedIncident === 'function'
  );
}

/** @param {number} incidentId @returns {Promise<boolean>} */
export async function notifyVerifiedIncident(incidentId) {
  if (!iosIncidentAlertsAvailable() || AppState.currentState !== 'active') return false;
  if (!Number.isSafeInteger(incidentId) || incidentId < 1) return false;
  try {
    return (await NativeModules.LaptopWatchPinnedTransport.notifyVerifiedIncident(incidentId)) === true;
  } catch (_) {
    // Never treat an unavailable native notification as a verified incident
    // delivery failure: the incident remains visible in the signed timeline.
    return false;
  }
}
