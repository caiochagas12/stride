export function exerciseLabel(name: string): string {
  return name.replace(/\b(?:dumbbell|machine|plate-loaded)\b/gi, "")
    .replace(/\s+/g, " ").replace(/^[\s-]+|[\s-]+$/g, "");
}
