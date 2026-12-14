type RandomUuid = () => string;
type RandomValues = (values: Uint8Array) => Uint8Array;

function uuidFromBytes(bytes: Uint8Array): string {
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = Array.from(bytes, value => value.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

export function createClientId(
  randomUuid: RandomUuid | null = globalThis.crypto?.randomUUID?.bind(globalThis.crypto) ?? null,
  randomValues: RandomValues | null = globalThis.crypto?.getRandomValues?.bind(globalThis.crypto) ?? null,
): string {
  if (randomUuid) return randomUuid();

  const bytes = new Uint8Array(16);
  if (randomValues) randomValues(bytes);
  else for (let index = 0; index < bytes.length; index += 1) bytes[index] = Math.floor(Math.random() * 256);
  return uuidFromBytes(bytes);
}
