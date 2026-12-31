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

        <div className="lg:col-span-7">
          <div className="card p-6 sm:p-8">
            {doneMsg ? (
              <div className="flex flex-col items-center py-8 text-center">
                <CheckCircle2 className="h-10 w-10 text-forest" />
                <h2 className="mt-3 text-xl font-bold text-ink">Message Received</h2>
                <p className="mt-2 text-sm text-stone-600">{doneMsg}</p>
                <button type="button" onClick={() => setDoneMsg("")} className="btn-secondary mt-6">
                  Send Another Message
                </button>
              </div>
            ) : (
              <form onSubmit={handleSubmit} className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="label-text">Your Name</label>
                    <input
                      type="text"
                      required
                      value={form.name}
                      onChange={(e) => setForm({ ...form, name: e.target.value })}
                      placeholder="e.g. Amina Hassan"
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
                      placeholder="you@shop.co.ke"
                      className="input-field"
                    />
                  </div>
                </div>
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label className="label-text">Phone Number (optional)</label>
                    <input
                      type="text"
                      value={form.phone}
                      onChange={(e) => setForm({ ...form, phone: e.target.value })}
                      placeholder="+254 7..."
                      className="input-field"
                    />
                  </div>
                  <div>
                    <label className="label-text">Shop Name (optional)</label>
                    <input
                      type="text"
                      value={form.shop_name}
                      onChange={(e) => setForm({ ...form, shop_name: e.target.value })}
                      placeholder="Your shop name"
                      className="input-field"
                    />
                  </div>
                </div>
                <div>
                  <label className="label-text">How can we help?</label>
                  <textarea
                    required
                    minLength={10}
                    rows={4}
                    value={form.message}
                    onChange={(e) => setForm({ ...form, message: e.target.value })}
                    placeholder="Tell us about your shop or question..."
                    className="input-field"
                  />
                </div>
                {error && <div className="rounded-xl bg-red-50 px-4 py-2.5 text-sm text-red-700">{error}</div>}
                <button type="submit" disabled={sending} className="btn-primary w-full py-3">
                  {sending ? "Sending..." : "Send Message"}
                </button>
              </form>
            )}
          </div>
        </div>
      </main>
      <PublicFooter />
    </div>
  );
}
