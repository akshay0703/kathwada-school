"use client";

import { api, type CurrentUser } from "@kathwada/api-client";
import { Button } from "@kathwada/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

type Message = { role: "admin" | "assistant"; text: string };

export default function AiAssistantPage() {
  const router = useRouter();
  const [user, setUser] = useState<CurrentUser | null>(null);
  const [checking, setChecking] = useState(true);

  const [input, setInput] = useState("");
  const [messages, setMessages] = useState<Message[]>([]);
  const [preview, setPreview] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .me()
      .then((u) => {
        if (cancelled) return;
        setUser(u);
        const allowed = u.is_superuser || u.role === "Admin";
        if (!allowed) router.replace("/dashboard");
      })
      .catch(() => router.replace("/login"))
      .finally(() => {
        if (!cancelled) setChecking(false);
      });
    return () => {
      cancelled = true;
    };
  }, [router]);

  function handleSend(e: React.FormEvent) {
    e.preventDefault();
    if (!input.trim()) return;
    setMessages((prev) => [...prev, { role: "admin", text: input }]);
    setInput("");
    // Mock response for this UI-only step — no backend/AI call yet.
    setPreview("AI preview will appear here.");
  }

  function handleConfirm() {
    setMessages((prev) => [...prev, { role: "assistant", text: "Changes confirmed (mock — no backend action taken yet)." }]);
    setPreview(null);
  }

  function handleCancel() {
    setMessages((prev) => [...prev, { role: "assistant", text: "Cancelled." }]);
    setPreview(null);
  }

  if (checking) return null;
  if (!user) return null;

  return (
    <main style={{ padding: "32px", fontFamily: "var(--font-body)", maxWidth: "760px" }}>
      <header style={{ borderBottom: "1px solid var(--line)", paddingBottom: "16px", marginBottom: "20px" }}>
        <Link href="/dashboard" style={{ fontSize: "13px", color: "var(--navy-primary)", textDecoration: "none" }}>
          ← Dashboard
        </Link>
        <h1 style={{ color: "var(--navy-primary)", fontSize: "22px", margin: "4px 0 0" }}>AI Assistant</h1>
        <p style={{ fontSize: "13px", opacity: 0.65, margin: "4px 0 0" }}>Admin-only. Describe a configuration change in plain English.</p>
      </header>

      <div style={panelStyle}>
        {messages.length === 0 ? (
          <p style={{ fontSize: "14px", opacity: 0.6 }}>No messages yet. Try &quot;Add Std 11 Commerce subjects&quot;.</p>
        ) : (
          <div style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
            {messages.map((m, i) => (
              <div
                key={i}
                style={{
                  alignSelf: m.role === "admin" ? "flex-end" : "flex-start",
                  background: m.role === "admin" ? "var(--navy-primary)" : "#fff",
                  color: m.role === "admin" ? "#fff" : "var(--ink)",
                  border: m.role === "admin" ? "none" : "1px solid var(--line-strong)",
                  borderRadius: "8px",
                  padding: "8px 12px",
                  fontSize: "14px",
                  maxWidth: "80%",
                }}
              >
                {m.text}
              </div>
            ))}
          </div>
        )}
      </div>

      <form onSubmit={handleSend} style={{ display: "flex", gap: "10px", marginBottom: "20px" }}>
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="e.g. Add Std 11 Commerce subjects"
          style={{ ...inputStyle, flex: 1 }}
        />
        <Button type="submit" disabled={!input.trim()}>
          Send
        </Button>
      </form>

      {preview && (
        <div style={{ ...panelStyle, borderColor: "var(--navy-primary)" }}>
          <h2 style={{ fontSize: "15px", color: "var(--navy-primary)", marginBottom: "8px" }}>Preview Changes</h2>
          <p style={{ fontSize: "14px" }}>{preview}</p>
          <div style={{ display: "flex", gap: "10px", marginTop: "12px" }}>
            <Button type="button" onClick={handleConfirm}>
              Confirm Changes
            </Button>
            <Button type="button" variant="secondary" onClick={handleCancel}>
              Cancel
            </Button>
          </div>
        </div>
      )}
    </main>
  );
}

const panelStyle: React.CSSProperties = {
  border: "1px solid var(--line)",
  borderRadius: "8px",
  padding: "16px",
  marginBottom: "20px",
  background: "var(--paper)",
  minHeight: "80px",
};
const inputStyle: React.CSSProperties = {
  padding: "10px 12px",
  borderRadius: "6px",
  border: "1px solid var(--line-strong)",
  fontSize: "14px",
  fontFamily: "var(--font-body)",
};
