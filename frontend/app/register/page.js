"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ArrowRight } from "lucide-react";
import { apiRequest, setStoredToken } from "@/lib/api";
import { useApp } from "@/lib/authContext";

export default function RegisterPage() {
  const { loadSession } = useApp();
  const router = useRouter();
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    phone: "",
    password: "",
    preferred_language: "en",
  });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await apiRequest("/auth/register", { method: "POST", body: form });
      const login = await apiRequest("/auth/login", {
        method: "POST",
        body: { email: form.email, password: form.password },
      });
      if (login.access_token) setStoredToken(login.access_token);
      await loadSession();
      router.push("/onboarding");
    } catch (err) {
      setError(err.message || "Could not create your account.");
    } finally {
      setLoading(false);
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
        <h1 className="text-2xl font-extrabold text-ink">Create your free shop account</h1>
        <p className="mt-1 text-sm text-stone-600">Take control of your shop&apos;s cash, credit, and stock in 2 minutes.</p>

        <form onSubmit={handleSubmit} className="mt-6 space-y-4">
          <div>
            <label className="label-text">Your Full Name</label>
            <input
              type="text"
              required
              minLength={2}
              value={form.full_name}
              onChange={(e) => setForm({ ...form, full_name: e.target.value })}
              placeholder="e.g. Grace Wanjiku"
              className="input-field"
            />
          </div>
          <div>
            <label className="label-text">Email Address</label>
            <input
              type="email"
              required
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              placeholder="you@yourshop.co.ke"
              className="input-field"
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <label className="label-text">Phone Number</label>
              <input
                type="text"
                value={form.phone}
                onChange={(e) => setForm({ ...form, phone: e.target.value })}
                placeholder="+254 7..."
                className="input-field"
              />
            </div>
            <div>
              <label className="label-text">Language</label>
              <select
                value={form.preferred_language}
                onChange={(e) => setForm({ ...form, preferred_language: e.target.value })}
                className="input-field"
              >
                <option value="en">English</option>
                <option value="sw">Kiswahili</option>
              </select>
            </div>
          </div>
          <div>
            <label className="label-text">Password (at least 8 characters)</label>
            <input
              type="password"
              required
              minLength={8}
              value={form.password}
              onChange={(e) => setForm({ ...form, password: e.target.value })}
              placeholder="Choose a strong password"
              className="input-field"
            />
          </div>

          {error && <div className="rounded-xl bg-red-50 px-4 py-2.5 text-sm font-medium text-red-700">{error}</div>}

          <button type="submit" disabled={loading} className="btn-primary w-full py-3">
            {loading ? "Setting up account..." : "Continue to Shop Setup"}
            <ArrowRight className="h-4 w-4" />
          </button>
        </form>

        <p className="mt-5 text-center text-xs text-stone-500">
          By creating an account, you agree to our{" "}
          <Link href="/legal" className="underline hover:text-forest">Terms &amp; Privacy Policy</Link>.
        </p>

        <p className="mt-4 text-center text-sm text-stone-600">
          Already have an account?{" "}
          <Link href="/login" className="font-bold text-forest hover:underline">Sign In</Link>
        </p>
      </div>
    </div>
  );
}
