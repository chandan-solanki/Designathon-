// Reads the `exp` claim out of a JWT's payload without verifying its
// signature. Safe only for this one purpose — scheduling a client-side
// expiry/refresh timer for a token this same browser just received from a
// trusted response (dev-login or MSAL) — never for authorization decisions;
// the backend re-validates every token's signature on every request
// regardless of anything computed here.
export function getJwtExpiryMs(token: string): number | null {
  const payloadSegment = token.split(".")[1];
  if (!payloadSegment) return null;
  try {
    const base64 = payloadSegment.replace(/-/g, "+").replace(/_/g, "/");
    const payload = JSON.parse(atob(base64)) as { exp?: unknown };
    return typeof payload.exp === "number" ? payload.exp * 1000 : null;
  } catch {
    return null;
  }
}
