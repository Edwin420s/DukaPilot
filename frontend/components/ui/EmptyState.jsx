"use client";

export default function EmptyState({ icon: Icon, title, description, actionLabel, onAction }) {
  return (
    <div className="card flex flex-col items-center justify-center px-6 py-12 text-center">
      {Icon && (
        <div className="mb-4 rounded-2xl bg-forest-soft p-3.5 text-forest">
          <Icon className="h-6 w-6" />
        </div>
      )}
      <h3 className="text-base font-bold text-ink">{title}</h3>
      <p className="mt-1.5 max-w-md text-sm text-stone-500">{description}</p>
      {actionLabel && onAction && (
        <button type="button" onClick={onAction} className="btn-primary mt-5">
          {actionLabel}
        </button>
      )}
    </div>
  );
}
