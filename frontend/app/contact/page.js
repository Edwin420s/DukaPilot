"use client";

import { useState } from "react";
import { CheckCircle2, Mail, MapPin, Phone } from "lucide-react";
import PublicNavbar from "@/components/layout/PublicNavbar";
import PublicFooter from "@/components/layout/PublicFooter";
import { apiRequest } from "@/lib/api";

export default function ContactPage() {
  const [form, setForm] = useState({ name: "", email: "", phone: "", shop_name: "", message: "" });
  const [sending, setSending] = useState(false);
  const [doneMsg, setDoneMsg] = useState("");
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setSending(true);
    setError("");
    try {
      const res = await apiRequest("/contact", { method: "POST", body: form });
      setDoneMsg(res.message);
      setForm({ name: "", email: "", phone: "", shop_name: "", message: "" });
    } catch (err) {
      setError(err.message || "Could not send message right now.");
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="flex min-h-screen flex-col bg-paper">
      <PublicNavbar />
      <main className="mx-auto grid max-w-5xl flex-1 gap-10 px-5 py-14 sm:px-6 lg:grid-cols-12">
        <div className="lg:col-span-5">
          <p className="text-xs font-bold uppercase tracking-widest text-forest">Contact Us</p>
          <h1 className="mt-2 text-3xl font-extrabold tracking-tight text-ink">
            Questions about setting up your shop or partnering with us?
          </h1>
          <p className="mt-3 text-sm leading-relaxed text-stone-600">
            Whether you run a single neighbourhood duka, manage several minimarts, or want to discuss retail partnerships and investment, we&apos;d love to hear from you.
          </p>

          <div className="mt-8 space-y-4 text-sm text-stone-700">
            <div className="flex items-center gap-3">
              <MapPin className="h-5 w-5 text-forest" />
              <span>Kilimani / Westlands, Nairobi, Kenya</span>
            </div>
            <div className="flex items-center gap-3">
              <Mail className="h-5 w-5 text-forest" />
              <span>support@dukapilot.co.ke</span>
            </div>
            <div className="flex items-center gap-3">
              <Phone className="h-5 w-5 text-forest" />
              <span>+254 700 123 456 (Mon–Sat, 8 AM – 6 PM EAT)</span>
            </div>
          </div>
        </div>

