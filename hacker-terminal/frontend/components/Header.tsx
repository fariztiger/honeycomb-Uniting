"use client";

import { useState } from "react";
import { KeyRound, ShieldAlert, ShieldCheck } from "lucide-react";
import { Button, Field, Toggle, inputClass } from "./ui";

interface HeaderProps {
  scopeText: string;
  onScopeChange: (value: string) => void;
  authorized: boolean;
  onAuthorizedChange: (value: boolean) => void;
  token: string;
  onTokenChange: (value: string) => void;
  operator: string;
  onOperatorChange: (value: string) => void;
  scopeCount: number;
}

export default function Header(props: HeaderProps) {
  const [showSettings, setShowSettings] = useState(!props.token);

  return (
    <header className="sticky top-0 z-40 border-b border-edge bg-black/70 backdrop-blur-md">
      <div className="flex flex-col gap-3 px-4 py-3 lg:flex-row lg:items-center">
        <div className="min-w-0 flex-1">
          <Field label="Target / Scope" hint={`${props.scopeCount} scope entr${props.scopeCount === 1 ? "y" : "ies"} · commas or spaces`}>
            <input
              className={inputClass}
              value={props.scopeText}
              onChange={(e) => props.onScopeChange(e.target.value)}
              placeholder="10.0.0.0/24, app.example.com, *.example.com"
              spellCheck={false}
              autoComplete="off"
            />
          </Field>
        </div>

        <div className="flex items-center gap-4">
          <div
            className={`flex items-center gap-3 rounded-lg border px-3 py-2 ${
              props.authorized ? "border-neon/40 bg-neon/5" : "border-amber-900/70 bg-amber-950/30"
            }`}
          >
            {props.authorized ? <ShieldCheck className="size-4 text-neon" /> : <ShieldAlert className="size-4 text-amber-400" />}
            <Toggle
              checked={props.authorized}
              onChange={props.onAuthorizedChange}
              label={props.authorized ? "Authorization confirmed" : "Authorization required"}
            />
          </div>
          <Button variant="ghost" onClick={() => setShowSettings((v) => !v)} aria-expanded={showSettings}>
            <KeyRound className="size-4" />
            API
          </Button>
        </div>
      </div>

      {showSettings && (
        <div className="grid gap-3 border-t border-edge bg-black/80 px-4 py-3 md:grid-cols-2">
          <Field label="API token" hint="Kept in this browser tab only (sessionStorage). Never sent anywhere except the API.">
            <input
              type="password"
              className={inputClass}
              value={props.token}
              onChange={(e) => props.onTokenChange(e.target.value)}
              placeholder="HT_API_TOKEN"
              autoComplete="off"
            />
          </Field>
          <Field label="Operator label" hint="Recorded in the audit log. Self-declared, not authenticated.">
            <input
              className={inputClass}
              value={props.operator}
              onChange={(e) => props.onOperatorChange(e.target.value)}
              placeholder="analyst"
              maxLength={64}
            />
          </Field>
        </div>
      )}
    </header>
  );
}
