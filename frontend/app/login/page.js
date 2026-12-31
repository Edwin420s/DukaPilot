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

      <div className="card w-full max-w-md p-7 sm:p-8">
        <h1 className="text-2xl font-extrabold text-ink">Welcome back</h1>
        <p className="mt-1 text-sm text-stone-600">Sign in to manage your shop&apos;s money and inventory.</p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="label-text">Email Address</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@yourshop.co.ke"
              className="input-field"
              disabled={mfaRequired}
            />
          </div>

          <div>
            <div className="flex items-center justify-between">
              <label className="label-text">Password</label>
              <Link href="/forgot-password" className="mb-1.5 text-xs font-semibold text-forest hover:underline">
                Forgot password?
              </Link>
            </div>
            <input
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              className="input-field"
              disabled={mfaRequired}
            />
          </div>

          {mfaRequired && (
            <div className="rounded-2xl border border-emerald-200 bg-forest-soft p-4">
              <div className="flex items-center gap-2 text-xs font-bold text-forest">
                <KeyRound className="h-4 w-4" />
                Two-Factor Authenticator Required
              </div>
              <p className="mt-1 text-xs text-stone-600">Enter the 6-digit code from your authenticator app.</p>
              <input
                type="text"
                required
                maxLength={6}
                value={mfaCode}
                onChange={(e) => setMfaCode(e.target.value)}
                placeholder="123456"
                className="input-field mt-2 text-center text-lg font-bold tracking-[0.3em] tabular-nums"
              />
            </div>
          )}

          {error && <div className="rounded-xl bg-red-50 px-4 py-2.5 text-sm font-medium text-red-700">{error}</div>}

          <button type="submit" disabled={loading} className="btn-primary w-full py-3">
            {loading ? "Signing in..." : mfaRequired ? "Verify & Sign In" : "Sign In"}
            <ArrowRight className="h-4 w-4" />
          </button>
        </form>

        {/* Instant Interactive Demo Box */}
        <div className="mt-6 border-t border-stone-200 pt-5">
          <div className="text-xs font-bold uppercase tracking-wide text-stone-500">
            Want to explore first without registering?
          </div>
          <div className="mt-3 grid gap-2">
            <button
              type="button"
              onClick={() => handleDemo("owner")}
              disabled={!!demoLoading}
              className="btn-secondary w-full justify-between"
            >
              <span className="inline-flex items-center gap-2">
                <Store className="h-4 w-4 text-forest" />
                <span>{demoLoading === "owner" ? "Opening Demo Shop..." : "Explore Demo Shop (Mama Amina's Minimart)"}</span>
              </span>
              <ArrowRight className="h-4 w-4 text-stone-400" />
            </button>
            <button
              type="button"
              onClick={() => handleDemo("admin")}
              disabled={!!demoLoading}
              className="inline-flex w-full items-center justify-between rounded-xl border border-stone-200 bg-stone-50 px-4 py-2 text-xs font-semibold text-stone-600 transition hover:bg-stone-100"
            >
              <span className="inline-flex items-center gap-2">
                <ShieldCheck className="h-3.5 w-3.5 text-forest" />
                <span>{demoLoading === "admin" ? "Opening Admin..." : "Explore Platform Administration View"}</span>
              </span>
              <ArrowRight className="h-3.5 w-3.5 text-stone-400" />
            </button>
          </div>
        </div>

        <p className="mt-6 text-center text-sm text-stone-600">
          New to DukaPilot?{" "}
          <Link href="/register" className="font-bold text-forest hover:underline">
            Create your free account
          </Link>
        </p>
      </div>
    </div>
  );
}
