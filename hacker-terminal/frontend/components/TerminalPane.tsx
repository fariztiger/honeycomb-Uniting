"use client";

import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";

export interface TerminalHandle {
  write(text: string): void;
  clear(): void;
}

/** xterm.js surface for raw tool output. Input is disabled: this is an output viewer, not a shell. */
const TerminalPane = forwardRef<TerminalHandle, { className?: string; banner?: string }>(function TerminalPane(
  { className = "", banner = "Ready. Run a job to stream its output here." },
  ref,
) {
  const hostRef = useRef<HTMLDivElement>(null);
  const termRef = useRef<Terminal | null>(null);

  useEffect(() => {
    const term = new Terminal({
      disableStdin: true,
      cursorBlink: false,
      convertEol: false,
      fontSize: 13,
      lineHeight: 1.25,
      scrollback: 5000,
      fontFamily: 'ui-monospace, SFMono-Regular, Menlo, Consolas, "Liberation Mono", monospace',
      theme: {
        background: "#030504",
        foreground: "#b8f5c8",
        cursor: "#3dff6e",
        selectionBackground: "#1d4a2c",
      },
    });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(hostRef.current as HTMLDivElement);
    fit.fit();
    term.writeln(`\x1b[38;2;61;255;110m${banner}\x1b[0m`);
    termRef.current = term;

    const onResize = () => fit.fit();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      term.dispose();
      termRef.current = null;
    };
  }, [banner]);

  useImperativeHandle(
    ref,
    () => ({
      write: (text: string) => termRef.current?.write(text),
      clear: () => termRef.current?.clear(),
    }),
    [],
  );

  return <div ref={hostRef} className={`h-full min-h-[320px] overflow-hidden rounded-lg border border-edge p-2 ${className}`} />;
});

export default TerminalPane;
