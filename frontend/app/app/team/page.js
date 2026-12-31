"use client";

import { useEffect, useState } from "react";
import { Plus, Shield, Trash2, UserCheck } from "lucide-react";
import { apiRequest } from "@/lib/api";
import { useApp } from "@/lib/authContext";
import Modal from "@/components/ui/Modal";

const ROLE_DESCRIPTIONS = [
  { role: "owner", title: "Owner", desc: "Full control of money, team, billing, settings, and reports." },
  { role: "manager", title: "Manager", desc: "Manages daily operations, stock, suppliers, customers, and cash counts." },
  { role: "cashier", title: "Cashier / Shop Assistant", desc: "Records counter sales, customer payments, and small shop expenses only." },
  { role: "accountant", title: "Accountant", desc: "Views & reconciles books, posts journal adjustments, and exports reports." },
  { role: "viewer", title: "Viewer (Read-Only)", desc: "Can view dashboards and reports without changing any records." },
];

export default function TeamPage() {
  const { activeBusiness, activeBusinessId, refreshTick, triggerRefresh, showToast } = useApp();
  const [members, setMembers] = useState([]);
  const [inviteOpen, setInviteOpen] = useState(false);
  const [form, setForm] = useState({ full_name: "", email: "", role: "cashier", temporary_password: "" });
  const [createdInfo, setCreatedInfo] = useState(null);

  useEffect(() => {
    if (!activeBusinessId) return;
    apiRequest(`/businesses/${activeBusinessId}/members`).then(setMembers).catch(() => {});
  }, [activeBusinessId, refreshTick]);

  const canManage = activeBusiness?.role === "owner";

  async function handleInvite(e) {
    e.preventDefault();
    try {
      const res = await apiRequest(`/businesses/${activeBusinessId}/members`, {
        method: "POST",
        body: {
          full_name: form.full_name,
          email: form.email,
          role: form.role,
          temporary_password: form.temporary_password || null,
        },
      });
      setCreatedInfo(res);
      setForm({ full_name: "", email: "", role: "cashier", temporary_password: "" });
      triggerRefresh();
      showToast(`Added ${res.full_name} as ${res.role}.`);
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleRoleChange(membershipId, nextRole) {
    try {
      await apiRequest(`/members/${membershipId}/role`, {
        method: "PATCH",
        body: { role: nextRole },
      });
      triggerRefresh();
      showToast("Staff role updated.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  async function handleRemove(membershipId) {
    try {
      await apiRequest(`/businesses/${activeBusinessId}/members/${membershipId}`, { method: "DELETE" });
      triggerRefresh();
      showToast("Team member access removed.");
    } catch (err) {
      showToast(err.message, "error");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold tracking-tight text-ink">Team &amp; Permissions</h1>
          <p className="text-sm text-stone-500">
            Every role is strictly enforced on the server so cashiers and assistants only access what you permit.
          </p>
        </div>
        {canManage && (
          <button type="button" onClick={() => { setCreatedInfo(null); setInviteOpen(true); }} className="btn-primary">
            <Plus className="h-4 w-4" /> Invite Staff Member
          </button>
        )}
      </div>

      {/* Role Reference Strip */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {ROLE_DESCRIPTIONS.map((r) => (
          <div key={r.role} className="card p-4">
            <div className="flex items-center gap-1.5 text-xs font-extrabold uppercase tracking-wide text-forest">
              <Shield className="h-3.5 w-3.5" /> {r.title}
            </div>
            <p className="mt-1.5 text-xs leading-relaxed text-stone-600">{r.desc}</p>
          </div>
        ))}
      </div>

      {/* Members Table */}
      <div className="card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-stone-200 bg-paper text-xs uppercase text-stone-500">
              <tr>
                <th className="px-5 py-3">Team Member</th>
                <th className="px-5 py-3">Role</th>
                <th className="px-5 py-3">Status</th>
                <th className="px-5 py-3 text-right">Manage</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-stone-100">
              {members.map((m) => (
                <tr key={m.membership_id}>
                  <td className="px-5 py-3.5">
                    <div className="font-bold text-ink">{m.full_name}</div>
                    <div className="text-xs text-stone-500">{m.email}</div>
                  </td>
                  <td className="px-5 py-3.5">
                    {canManage ? (
                      <select
                        value={m.role}
                        onChange={(e) => handleRoleChange(m.membership_id, e.target.value)}
                        className="input-field w-40 py-1.5 text-xs font-semibold capitalize"
                      >
                        {ROLE_DESCRIPTIONS.map((r) => (
                          <option key={r.role} value={r.role}>{r.title}</option>
                        ))}
                      </select>
                    ) : (
                      <span className="font-semibold capitalize text-ink">{m.role}</span>
                    )}
                  </td>
                  <td className="px-5 py-3.5">
                    <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${m.status === "active" ? "bg-emerald-50 text-emerald-800" : "bg-stone-100 text-stone-500"}`}>
                      {m.status}
                    </span>
                  </td>
                  <td className="px-5 py-3.5 text-right">
                    {canManage && m.role !== "owner" && m.status === "active" && (
                      <button
                        type="button"
                        onClick={() => handleRemove(m.membership_id)}
                        className="rounded-lg p-1.5 text-stone-400 hover:bg-red-50 hover:text-red-700"
                        title="Remove access"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Invite Modal */}
      <Modal open={inviteOpen} onClose={() => setInviteOpen(false)} title="Invite Staff Member or Accountant">
        {createdInfo ? (
          <div className="space-y-4">
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-950">
              <div className="flex items-center gap-2 font-bold">
                <UserCheck className="h-4 w-4" /> Access Granted to {createdInfo.full_name}
              </div>
              <p className="mt-1 text-xs">
                Email: <strong>{createdInfo.email}</strong> · Role: <strong className="capitalize">{createdInfo.role}</strong>
              </p>
              {createdInfo.temporary_password && (
                <p className="mt-2 rounded-lg bg-white px-3 py-2 font-mono text-xs text-ink">
                  Temporary password: <strong>{createdInfo.temporary_password}</strong>
                </p>
              )}
            </div>
            <button type="button" onClick={() => setInviteOpen(false)} className="btn-primary w-full">Done</button>
          </div>
        ) : (
          <form onSubmit={handleInvite} className="space-y-4">
            <div>
              <label className="label-text">Full Name</label>
              <input required type="text" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} placeholder="e.g. Brian Otieno" className="input-field" />
            </div>
            <div>
              <label className="label-text">Email Address</label>
              <input required type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} placeholder="staff@yourshop.co.ke" className="input-field" />
            </div>
            <div>
              <label className="label-text">Permission Role</label>
              <select value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })} className="input-field">
                {ROLE_DESCRIPTIONS.map((r) => (
                  <option key={r.role} value={r.role}>{r.title} — {r.desc}</option>
                ))}
              </select>
            </div>
            <div>
              <label className="label-text">Temporary Password (optional for new user)</label>
              <input type="text" minLength={8} value={form.temporary_password} onChange={(e) => setForm({ ...form, temporary_password: e.target.value })} placeholder="Leave blank for default password" className="input-field" />
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setInviteOpen(false)} className="btn-secondary">Cancel</button>
              <button type="submit" className="btn-primary">Grant Access</button>
            </div>
          </form>
        )}
      </Modal>
    </div>
  );
}
