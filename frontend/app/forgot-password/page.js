"use client";

import Link from "next/link";
import { useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { apiRequest } from "@/lib/api";

export default function ForgotPasswordPage() {
  const [step, setStep] = useState("request"); // request | reset | done
  const [email, setEmail] = useState("");
  const [token, setToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [info, setInfo] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleRequest(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const res = await apiRequest("/auth/forgot-password", { method: "POST", body: { email } });
      setInfo(res.message);
      if (res.reset_token) setToken(res.reset_token);
      setStep("reset");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleReset(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await apiRequest("/auth/reset-password", {
        method: "POST",
        body: { token, new_password: newPassword },
      });
      setStep("done");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-paper px-4 py-12">
      <div className="card w-full max-w-md p-7 sm:p-8">
        <h1 className="text-2xl font-extrabold text-ink">Password Recovery</h1>

        {step === "request" && (
          <form onSubmit={handleRequest} className="mt-5 space-y-4">
            <p className="text-sm text-stone-600">
              Enter your account email and we will issue a secure one-time recovery code.
            </p>
            <div>
              <label className="label-text">Email Address</label>
              <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} className="input-field" />
            </div>
            {error && <div className="rounded-xl bg-red-50 px-4 py-2 text-sm text-red-700">{error}</div>}
            <button type="submit" disabled={loading} className="btn-primary w-full py-3">
              {loading ? "Sending..." : "Request Recovery Code"}
            </button>
          </form>
        )}

        {step === "reset" && (
          <form onSubmit={handleReset} className="mt-5 space-y-4">
            <p className="rounded-xl bg-forest-soft px-4 py-3 text-xs text-forest">{info}</p>
            <div>
              <label className="label-text">Recovery Token</label>
              <input type="text" required value={token} onChange={(e) => setToken(e.target.value)} className="input-field" />
            </div>
            <div>
              <label className="label-text">New Password (min 8 characters)</label>
              <input
                type="password"
                required
                minLength={8}
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                className="input-field"
              />
            </div>
            {error && <div className="rounded-xl bg-red-50 px-4 py-2 text-sm text-red-700">{error}</div>}
            <button type="submit" disabled={loading} className="btn-primary w-full py-3">
              {loading ? "Updating..." : "Set New Password"}
            </button>
          </form>
        )}

        {step === "done" && (
          <div className="mt-6 flex flex-col items-center text-center">
            <CheckCircle2 className="h-10 w-10 text-forest" />
            <h2 className="mt-3 text-lg font-bold text-ink">Password Updated</h2>
            <p className="mt-1 text-sm text-stone-600">All previous sessions were signed out for safety.</p>
            <Link href="/login" className="btn-primary mt-5 w-full">Sign In with New Password</Link>
          </div>
        )}

        <p className="mt-6 text-center text-sm text-stone-600">
          <Link href="/login" className="font-semibold text-forest hover:underline">&larr; Back to Sign In</Link>
        </p>
      </div>
    </div>
  );
}
