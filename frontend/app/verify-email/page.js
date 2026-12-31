"use client";

import Link from "next/link";
import { useState } from "react";
import { CheckCircle2 } from "lucide-react";
import { apiRequest } from "@/lib/api";

export default function VerifyEmailPage() {
  const [token, setToken] = useState("");
  const [done, setDone] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function handleVerify(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await apiRequest("/auth/verify-email", { method: "POST", body: { token } });
      setDone(true);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-paper px-4 py-12">
      <div className="card w-full max-w-md p-7 sm:p-8">
        <h1 className="text-2xl font-extrabold text-ink">Verify Your Email</h1>
        {done ? (
          <div className="mt-6 flex flex-col items-center text-center">
            <CheckCircle2 className="h-10 w-10 text-forest" />
            <p className="mt-3 text-sm font-semibold text-ink">Your email address is now verified.</p>
            <Link href="/app" className="btn-primary mt-5 w-full">Go to My Shop</Link>
          </div>
        ) : (
          <form onSubmit={handleVerify} className="mt-5 space-y-4">
            <p className="text-sm text-stone-600">Paste your verification token below to confirm your email.</p>
            <div>
              <label className="label-text">Verification Token</label>
              <input type="text" required value={token} onChange={(e) => setToken(e.target.value)} className="input-field" />
            </div>
            {error && <div className="rounded-xl bg-red-50 px-4 py-2 text-sm text-red-700">{error}</div>}
            <button type="submit" disabled={loading} className="btn-primary w-full py-3">
              {loading ? "Verifying..." : "Verify Email"}
            </button>
          </form>
        )}
      </div>
    </div>
  );
}
