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

