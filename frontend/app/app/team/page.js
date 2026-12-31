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

