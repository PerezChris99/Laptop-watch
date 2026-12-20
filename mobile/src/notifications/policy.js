// @ts-check
/** Pure, testable push enrollment policy. Native transport availability and
 * owner-signed relay registration are checked independently at runtime.
 */
/** @param {{ownerOptedIn:boolean,relayConfigured:boolean,firebaseConfigured:boolean}} state @returns {boolean} */
export function canEnablePush(state) {
  return (
    state?.ownerOptedIn === true && state?.relayConfigured === true && state?.firebaseConfigured === true
  );
}
