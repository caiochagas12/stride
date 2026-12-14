import type { ComponentPropsWithRef } from "react";
export type ButtonProps = ComponentPropsWithRef<"button">;
export function Button(props: ButtonProps) {
  return <button {...props} />;
}
