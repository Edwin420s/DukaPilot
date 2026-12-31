"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight, KeyRound, ShieldCheck, Store } from "lucide-react";
import { apiRequest, setStoredToken } from "@/lib/api";
import { useApp } from "@/lib/authContext";

export default function LoginPage() {
  const { loadSession, demoSignIn } = useApp();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [mfaCode, setMfaCode] = useState("");
  const [mfaRequired, setMfaRequired] = useState(false);
  const [loading, setLoading] = useState(false);
  const [demoLoading, setDemoLoading] = useState("");
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await apiRequest("/auth/login", {
        method: "POST",
        body: { email, password, mfa_code: mfaRequired ? mfaCode : null },
      });
      if (res.mfa_required) {
        setMfaRequired(true);
        setLoading(false);
        return;
      }
      if (res.access_token) setStoredToken(res.access_token);
      await loadSession();
      router.push("/app");
    } catch (err) {
      setError(err.message || "Invalid email or password.");
    } finally {
      setLoading(false);
    }
  }

  async function handleDemo(role) {
    setError("");
    setDemoLoading(role);
    try {
      await demoSignIn(role);
      router.push(role === "admin" ? "/app/admin" : "/app");
    } catch (err) {
      setError(err.message || "Could not open demo shop.");
    } finally {
      setDemoLoading("");
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-paper px-4 py-12">
      <Link href="/" className="mb-6 flex items-center gap-2.5">
        <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-forest text-lg font-extrabold text-white">
          D
        </span>
        <div>
          <div className="text-xl font-extrabold text-ink leading-none">DukaPilot</div>
          <div className="text-xs text-stone-500">Daily Money Control</div>
        </div>
      </Link>

