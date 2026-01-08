"use client";

import { useState, useEffect, useCallback, useRef } from "react";
import Link from "next/link";
import {
  DndContext,
  closestCenter,
  KeyboardSensor,
  PointerSensor,
  useSensor,
  useSensors,
  DragEndEvent,
} from "@dnd-kit/core";
import {
  arrayMove,
  SortableContext,
  sortableKeyboardCoordinates,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface FieldDefinition {
  id: string;
  key: string;
  label: string;
  prompt: string;
  validation: string | null;
  field_type: string;
  parent_key: string | null;
  sequence: number;
  required: boolean;
  is_active: boolean;
  condition: string | null;
  group_key: string | null;
  agent_hint: string | null;
}

type FieldFormData = Omit<FieldDefinition, "id">;
type PartialFieldUpdate = Partial<FieldFormData>;

// Enum definitions for field configuration
const FIELD_TYPES = [
  { value: "string", label: "Text", desc: "Free-form text input" },
  { value: "int", label: "Number", desc: "Integer values" },
  { value: "boolean", label: "Yes/No", desc: "Boolean true/false" },
  { value: "email", label: "Email", desc: "Email address with validation" },
  { value: "phone", label: "Phone", desc: "Phone number" },
  { value: "date", label: "Date", desc: "Date value" },
  { value: "select", label: "Select", desc: "Choice from options" },
];

const GROUP_KEYS = [
  { value: "", label: "None", desc: "Not part of a repeatable group" },
  { value: "vehicle", label: "Vehicle", desc: "Vehicle-related fields (repeatable)" },
  { value: "driver", label: "Driver", desc: "Driver-related fields (repeatable)" },
];

const CONDITION_OPERATORS = [
  { value: "equals", label: "Equals", symbol: "=" },
  { value: "not_equals", label: "Not Equals", symbol: "!=" },
  { value: "contains", label: "Contains", symbol: "contains" },
  { value: "not_contains", label: "Does Not Contain", symbol: "!contains" },
];

// Condition Builder Component
function ConditionBuilder({
  fields,
  value,
  onChange,
}: {
  fields: FieldDefinition[];
  value: string | null;
  onChange: (cond: string | null) => void;
}) {
  const [enabled, setEnabled] = useState(!!value);
  const [condField, setCondField] = useState("");
  const [condOperator, setCondOperator] = useState("equals");
  const [condValue, setCondValue] = useState("");

  useEffect(() => {
    if (value) {
      try {
        const parsed = JSON.parse(value);
        setCondField(parsed.field || "");
        setCondValue(parsed.value || parsed.equals || parsed.not_equals || parsed.contains || parsed.not_contains || "");
        if (parsed.equals) setCondOperator("equals");
        else if (parsed.not_equals) setCondOperator("not_equals");
        else if (parsed.contains) setCondOperator("contains");
        else if (parsed.not_contains) setCondOperator("not_contains");
        setEnabled(true);
      } catch {
        setEnabled(false);
      }
    } else {
      setEnabled(false);
      setCondField("");
      setCondOperator("equals");
      setCondValue("");
    }
  }, [value]);

  const updateCondition = (field: string, operator: string, val: string) => {
    if (!field || !val) {
      onChange(null);
      return;
    }
    const cond: Record<string, string> = { field };
    cond[operator] = val;
    onChange(JSON.stringify(cond));
  };

  const handleToggle = (on: boolean) => {
    setEnabled(on);
    if (!on) {
      onChange(null);
    } else if (condField && condValue) {
      updateCondition(condField, condOperator, condValue);
    }
  };

  if (!enabled) {
    return (
      <button
        type="button"
        onClick={() => handleToggle(true)}
        className="w-full border border-dashed border-gray-300 rounded-lg px-3 py-2 text-sm text-gray-500 hover:border-indigo-400 hover:text-indigo-600 transition-colors"
      >
        + Add Condition
      </button>
    );
  }

  return (
    <div className="border border-gray-200 rounded-lg p-3 bg-gray-50 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-xs font-medium text-gray-600 uppercase">Show this field only if:</span>
        <button
          type="button"
          onClick={() => handleToggle(false)}
          className="text-xs text-red-500 hover:text-red-700"
        >
          Remove
        </button>
      </div>
      <div className="flex gap-2">
        <select
          value={condField}
          onChange={(e) => {
            setCondField(e.target.value);
            updateCondition(e.target.value, condOperator, condValue);
          }}
          className="flex-1 border border-gray-300 rounded px-2 py-1.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
        >
          <option value="">Select field...</option>
          {fields.map((f) => (
            <option key={f.key} value={f.key}>{f.label}</option>
          ))}
        </select>
        <select
          value={condOperator}
          onChange={(e) => {
            setCondOperator(e.target.value);
            updateCondition(condField, e.target.value, condValue);
          }}
          className="border border-gray-300 rounded px-2 py-1.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
        >
          {CONDITION_OPERATORS.map((op) => (
            <option key={op.value} value={op.value}>{op.symbol}</option>
          ))}
        </select>
        <input
          type="text"
          value={condValue}
          onChange={(e) => {
            setCondValue(e.target.value);
            updateCondition(condField, condOperator, e.target.value);
          }}
          placeholder="value"
          className="flex-1 border border-gray-300 rounded px-2 py-1.5 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
        />
      </div>
      {condField && condValue && (
        <p className="text-xs text-indigo-600">
          Shows when "{fields.find(f => f.key === condField)?.label || condField}" {CONDITION_OPERATORS.find(o => o.value === condOperator)?.label.toLowerCase()} "{condValue}"
        </p>
      )}
    </div>
  );
}

// Sortable Field Item Component
function SortableFieldItem({
  field,
  index,
  onEdit,
  onToggleActive,
}: {
  field: FieldDefinition;
  index: number;
  onEdit: (field: FieldDefinition) => void;
  onToggleActive: (field: FieldDefinition) => void;
}) {
  const {
    attributes,
    listeners,
    setNodeRef,
    transform,
    transition,
    isDragging,
  } = useSortable({ id: field.id });

  const style = {
    transform: CSS.Transform.toString(transform),
    transition,
  };

  return (
    <div
      ref={setNodeRef}
      style={style}
      className={`px-6 py-4 flex items-center gap-4 hover:bg-gray-50 transition-colors ${
        !field.is_active ? "opacity-50" : ""
      } ${isDragging ? "bg-indigo-50 shadow-lg z-50 relative" : ""}`}
    >
      {/* Drag handle */}
      <button
        className="cursor-grab active:cursor-grabbing touch-none p-1 -ml-2 text-gray-400 hover:text-gray-600"
        {...attributes}
        {...listeners}
      >
        <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 8h16M4 16h16" />
        </svg>
      </button>

      <div className="w-8 h-8 bg-gray-100 rounded-full flex items-center justify-center text-sm font-medium text-gray-600 shrink-0">
        {index + 1}
      </div>
      <div
        className="flex-1 min-w-0 cursor-pointer"
        onClick={() => onEdit(field)}
      >
        <div className="flex items-center gap-2 flex-wrap">
          <span className="font-medium text-gray-900">{field.label}</span>
          <span className="text-xs bg-gray-100 text-gray-600 px-2 py-0.5 rounded font-mono">
            {field.key}
          </span>
          <span className="text-xs bg-blue-100 text-blue-600 px-2 py-0.5 rounded">
            {FIELD_TYPES.find(t => t.value === field.field_type)?.label || field.field_type}
          </span>
          {field.required && (
            <span className="text-xs bg-red-100 text-red-600 px-2 py-0.5 rounded">
              required
            </span>
          )}
          {field.group_key && (
            <span className="text-xs bg-purple-100 text-purple-600 px-2 py-0.5 rounded">
              {GROUP_KEYS.find(g => g.value === field.group_key)?.label || field.group_key}
            </span>
          )}
          {field.condition && (
            <span className="text-xs bg-amber-100 text-amber-700 px-2 py-0.5 rounded">
              conditional
            </span>
          )}
        </div>
        <p className="text-sm text-gray-500 truncate mt-1">{field.prompt}</p>
      </div>
      <div className="flex items-center gap-2 shrink-0">
        <button
          onClick={(e) => {
            e.stopPropagation();
            onToggleActive(field);
          }}
          className={`text-xs px-3 py-1.5 rounded transition-colors ${
            field.is_active
              ? "bg-green-100 text-green-700 hover:bg-green-200"
              : "bg-gray-100 text-gray-600 hover:bg-gray-200"
          }`}
        >
          {field.is_active ? "Active" : "Inactive"}
        </button>
      </div>
    </div>
  );
}


// Field Edit Modal Component
function FieldModal({
  isOpen,
  field,
  fields,
  onClose,
  onSave,
  onDelete,
}: {
  isOpen: boolean;
  field: FieldDefinition | null; // null = creating new
  fields: FieldDefinition[];
  onClose: () => void;
  onSave: (id: string | null, changes: PartialFieldUpdate) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}) {
  const isEditing = field !== null;
  const [formData, setFormData] = useState<FieldFormData>({
    key: "",
    label: "",
    prompt: "",
    validation: null,
    field_type: "string",
    parent_key: null,
    sequence: 0,
    required: true,
    is_active: true,
    condition: null,
    group_key: null,
    agent_hint: null,
  });
  const [saving, setSaving] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Track original values to compute diff
  const originalRef = useRef<FieldFormData | null>(null);

  // Initialize form when modal opens
  useEffect(() => {
    if (isOpen) {
      if (field) {
        const data: FieldFormData = {
          key: field.key,
          label: field.label,
          prompt: field.prompt,
          validation: field.validation,
          field_type: field.field_type,
          parent_key: field.parent_key,
          sequence: field.sequence,
          required: field.required,
          is_active: field.is_active,
          condition: field.condition,
          group_key: field.group_key,
          agent_hint: field.agent_hint,
        };
        setFormData(data);
        originalRef.current = { ...data };
      } else {
        const newData: FieldFormData = {
          key: "",
          label: "",
          prompt: "",
          validation: null,
          field_type: "string",
          parent_key: null,
          sequence: fields.length * 10 + 10,
          required: true,
          is_active: true,
          condition: null,
          group_key: null,
          agent_hint: null,
        };
        setFormData(newData);
        originalRef.current = null;
      }
      setError(null);
    }
  }, [isOpen, field, fields.length]);

  // Compute changed fields only
  const getChangedFields = useCallback((): PartialFieldUpdate => {
    if (!isEditing || !originalRef.current) {
      // Creating new - send all fields
      return formData;
    }

    const changes: PartialFieldUpdate = {};
    const keys = Object.keys(formData) as (keyof FieldFormData)[];

    for (const key of keys) {
      const newVal = formData[key];
      const oldVal = originalRef.current[key];

      // Compare values - handle null/undefined and different types
      if (newVal !== oldVal) {
        (changes as Record<string, unknown>)[key] = newVal;
      }
    }

    return changes;
  }, [formData, isEditing]);

  const handleSave = async () => {
    setSaving(true);
    setError(null);

    try {
      const changes = getChangedFields();

      // Validate required fields for new entries
      if (!isEditing) {
        if (!formData.key || !formData.label || !formData.prompt) {
          throw new Error("Step ID, Display Name, and Agent Instructions are required");
        }
      }

      // Only save if there are changes (or creating new)
      if (!isEditing || Object.keys(changes).length > 0) {
        console.log("Saving field changes:", { id: field?.id, changes });
        await onSave(field?.id || null, changes);
        onClose();
      } else {
        onClose(); // No changes, just close
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save");
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!field || !confirm("Are you sure you want to delete this step?")) return;

    setDeleting(true);
    try {
      await onDelete(field.id);
      onClose();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete");
    } finally {
      setDeleting(false);
    }
  };

  const updateField = <K extends keyof FieldFormData>(key: K, value: FieldFormData[K]) => {
    setFormData(prev => ({ ...prev, [key]: value }));
  };

  if (!isOpen) return null;

  const changedCount = Object.keys(getChangedFields()).length;

  return (
    <div className="fixed inset-0 z-50 overflow-y-auto">
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/50 transition-opacity"
        onClick={onClose}
      />

      {/* Modal */}
      <div className="flex min-h-full items-center justify-center p-4">
        <div className="relative bg-white rounded-2xl shadow-xl w-full max-w-2xl max-h-[90vh] overflow-hidden">
          {/* Header */}
          <div className="flex items-center justify-between px-6 py-4 border-b border-gray-200">
            <div>
              <h2 className="text-lg font-semibold text-gray-900">
                {isEditing ? "Edit Step" : "Add Collection Step"}
              </h2>
              <p className="text-sm text-gray-500">
                {isEditing
                  ? changedCount > 0
                    ? `${changedCount} field${changedCount > 1 ? "s" : ""} modified`
                    : "No changes yet"
                  : "Configure what the agent collects at this step"}
              </p>
            </div>
            <button
              onClick={onClose}
              className="text-gray-400 hover:text-gray-600 transition-colors"
            >
              <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>

          {/* Body */}
          <div className="p-6 overflow-y-auto max-h-[calc(90vh-160px)] space-y-5">
            {error && (
              <div className="bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg text-sm">
                {error}
              </div>
            )}

            {/* Step identification */}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Step ID</label>
                <input
                  type="text"
                  value={formData.key}
                  onChange={(e) => updateField("key", e.target.value)}
                  placeholder="e.g. zip_code"
                  disabled={isEditing} // Can't change key after creation
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent font-mono disabled:bg-gray-100 disabled:cursor-not-allowed"
                />
                <p className="text-xs text-gray-500 mt-1">
                  {isEditing ? "Cannot change after creation" : "Unique identifier for this step"}
                </p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Display Name</label>
                <input
                  type="text"
                  value={formData.label}
                  onChange={(e) => updateField("label", e.target.value)}
                  placeholder="e.g. ZIP Code"
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                />
                <p className="text-xs text-gray-500 mt-1">What the agent calls this info</p>
              </div>
            </div>

            {/* Agent instructions */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Agent Instructions</label>
              <textarea
                value={formData.prompt}
                onChange={(e) => updateField("prompt", e.target.value)}
                placeholder="How should the agent ask for this? What context should it provide?"
                rows={3}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
              />
              <p className="text-xs text-gray-500 mt-1">Natural language instructions for how the agent should collect this</p>
            </div>

            {/* Agent behavior hint */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">
                Agent Behavior Hint
                <span className="ml-2 text-xs font-normal text-gray-400">(optional)</span>
              </label>
              <textarea
                value={formData.agent_hint || ""}
                onChange={(e) => updateField("agent_hint", e.target.value || null)}
                placeholder="e.g. Be empathetic if user hesitates, offer to explain why we need this info"
                rows={2}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
              />
              <p className="text-xs text-gray-500 mt-1">Semantic guidance for LLM behavior - tone, empathy, handling edge cases</p>
            </div>

            {/* Type and Order */}
            <div className="grid grid-cols-2 gap-4">
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Expected Answer</label>
                <select
                  value={formData.field_type}
                  onChange={(e) => updateField("field_type", e.target.value)}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                >
                  {FIELD_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>{t.label}</option>
                  ))}
                </select>
                <p className="text-xs text-gray-500 mt-1">
                  {FIELD_TYPES.find(t => t.value === formData.field_type)?.desc}
                </p>
              </div>
              <div>
                <label className="block text-sm font-medium text-gray-700 mb-1">Order</label>
                <input
                  type="number"
                  value={formData.sequence}
                  onChange={(e) => updateField("sequence", parseInt(e.target.value) || 0)}
                  className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                />
                <p className="text-xs text-gray-500 mt-1">Lower values run first</p>
              </div>
            </div>

            {/* Collection Loop */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Collection Loop</label>
              <select
                value={formData.group_key || ""}
                onChange={(e) => updateField("group_key", e.target.value || null)}
                className="w-full border border-gray-300 rounded-lg px-3 py-2 text-sm focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
              >
                {GROUP_KEYS.map((g) => (
                  <option key={g.value} value={g.value}>{g.label}</option>
                ))}
              </select>
              <p className="text-xs text-gray-500 mt-1">
                {GROUP_KEYS.find(g => g.value === (formData.group_key || ""))?.desc}
              </p>
            </div>

            {/* Condition Builder */}
            <div>
              <label className="block text-sm font-medium text-gray-700 mb-1">Branch Condition</label>
              <ConditionBuilder
                fields={fields.filter(f => f.id !== field?.id)} // Exclude self
                value={formData.condition}
                onChange={(cond) => updateField("condition", cond)}
              />
            </div>

            {/* Behavior flags */}
            <div className="pt-2 border-t border-gray-200">
              <label className="block text-xs font-medium text-gray-500 uppercase mb-3">Behavior</label>
              <div className="flex items-center gap-6">
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={formData.required}
                    onChange={(e) => updateField("required", e.target.checked)}
                    className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span className="text-sm text-gray-700">Must collect</span>
                </label>
                <label className="flex items-center gap-2 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={formData.is_active}
                    onChange={(e) => updateField("is_active", e.target.checked)}
                    className="rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                  />
                  <span className="text-sm text-gray-700">Enabled</span>
                </label>
              </div>
            </div>
          </div>

          {/* Footer */}
          <div className="flex items-center justify-between px-6 py-4 border-t border-gray-200 bg-gray-50">
            <div>
              {isEditing && (
                <button
                  onClick={handleDelete}
                  disabled={deleting || saving}
                  className="text-sm text-red-600 hover:text-red-800 disabled:opacity-50"
                >
                  {deleting ? "Deleting..." : "Delete Step"}
                </button>
              )}
            </div>
            <div className="flex items-center gap-3">
              <button
                onClick={onClose}
                disabled={saving || deleting}
                className="px-4 py-2 text-sm text-gray-600 hover:text-gray-800 disabled:opacity-50"
              >
                Cancel
              </button>
              <button
                onClick={handleSave}
                disabled={saving || deleting || (!isEditing && (!formData.key || !formData.label))}
                className="px-4 py-2 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              >
                {saving
                  ? "Saving..."
                  : isEditing
                  ? changedCount > 0
                    ? `Save ${changedCount} Change${changedCount > 1 ? "s" : ""}`
                    : "No Changes"
                  : "Add Step"}
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function AdminFieldsPage() {
  const [fields, setFields] = useState<FieldDefinition[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [reordering, setReordering] = useState(false);

  // Modal state
  const [modalOpen, setModalOpen] = useState(false);
  const [editingField, setEditingField] = useState<FieldDefinition | null>(null);

  // DnD sensors
  const sensors = useSensors(
    useSensor(PointerSensor, {
      activationConstraint: {
        distance: 8,
      },
    }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
    })
  );

  useEffect(() => {
    fetchFields();
  }, []);

  const fetchFields = async () => {
    try {
      const res = await fetch(`${API_URL}/api/admin/fields`);
      if (!res.ok) throw new Error("Failed to fetch fields");
      const data = await res.json();
      setFields(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load fields");
    } finally {
      setLoading(false);
    }
  };

  const handleSave = async (id: string | null, changes: PartialFieldUpdate) => {
    if (id) {
      // Update existing - send only changed fields (partial update)
      console.log(`PATCH /fields/${id} with partial:`, changes);
      const res = await fetch(`${API_URL}/api/admin/fields/${id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(changes),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to update field");
      }
    } else {
      // Create new - send all fields
      console.log("POST /fields with:", changes);
      const res = await fetch(`${API_URL}/api/admin/fields`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(changes),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || "Failed to create field");
      }
    }
    await fetchFields();
  };

  const handleDelete = async (id: string) => {
    const res = await fetch(`${API_URL}/api/admin/fields/${id}`, {
      method: "DELETE",
    });
    if (!res.ok) throw new Error("Failed to delete field");
    await fetchFields();
  };

  const handleToggleActive = async (field: FieldDefinition) => {
    try {
      const res = await fetch(`${API_URL}/api/admin/fields/${field.id}`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: !field.is_active }),
      });
      if (!res.ok) throw new Error("Failed to update field");
      await fetchFields();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update field");
    }
  };

  const handleDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event;

    if (!over || active.id === over.id) return;

    const oldIndex = fields.findIndex((f) => f.id === active.id);
    const newIndex = fields.findIndex((f) => f.id === over.id);

    // Optimistically update the UI
    const newFields = arrayMove(fields, oldIndex, newIndex);
    setFields(newFields);

    // Save new order to backend
    setReordering(true);
    try {
      const reorderPayload = newFields.map((field, index) => ({
        id: field.id,
        sequence: (index + 1) * 10,
      }));

      const res = await fetch(`${API_URL}/api/admin/fields/reorder`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ fields: reorderPayload }),
      });

      if (!res.ok) {
        throw new Error("Failed to save order");
      }
    } catch (err) {
      // Revert on error
      setError(err instanceof Error ? err.message : "Failed to reorder");
      await fetchFields();
    } finally {
      setReordering(false);
    }
  };

  const openCreateModal = () => {
    setEditingField(null);
    setModalOpen(true);
  };

  const openEditModal = (field: FieldDefinition) => {
    setEditingField(field);
    setModalOpen(true);
  };

  const closeModal = () => {
    setModalOpen(false);
    setEditingField(null);
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600"></div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200 px-6 py-4">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-4">
            <Link href="/" className="flex items-center gap-2">
              <div className="w-8 h-8 bg-indigo-600 rounded-lg flex items-center justify-center">
                <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                </svg>
              </div>
              <span className="text-xl font-bold text-gray-900">Coverix Admin</span>
            </Link>
            <span className="text-gray-400">/</span>
            <span className="text-gray-600">Collection Steps</span>
          </div>
          <div className="flex items-center gap-4">
            <Link href="/admin/conversations" className="text-sm text-gray-600 hover:text-gray-900">
              Sessions
            </Link>
            <Link href="/admin/flow" className="text-sm text-gray-600 hover:text-gray-900">
              Agent Flow
            </Link>
          </div>
        </div>
      </header>

      <div className="max-w-5xl mx-auto px-6 py-8">
        {error && (
          <div className="mb-6 bg-red-50 border border-red-200 text-red-700 px-4 py-3 rounded-lg">
            {error}
            <button onClick={() => setError(null)} className="float-right">&times;</button>
          </div>
        )}

        {/* Fields List */}
        <div className="bg-white rounded-xl shadow-sm border border-gray-200">
          <div className="px-6 py-4 border-b border-gray-200 flex items-center justify-between">
            <div>
              <h2 className="text-lg font-semibold text-gray-900">Collection Steps</h2>
              <p className="text-sm text-gray-500">
                {fields.length} steps configured
                {fields.length > 1 && (
                  <span className="text-gray-400 ml-2">- Drag to reorder</span>
                )}
              </p>
            </div>
            <button
              onClick={openCreateModal}
              className="bg-indigo-600 text-white text-sm font-medium px-4 py-2 rounded-lg hover:bg-indigo-700 transition-colors flex items-center gap-2"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
              </svg>
              Add Step
            </button>
          </div>

          <div className={`divide-y divide-gray-100 ${reordering ? "opacity-50 pointer-events-none" : ""}`}>
            {fields.length === 0 ? (
              <div className="px-6 py-12 text-center">
                <div className="w-16 h-16 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                  <svg className="w-8 h-8 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
                  </svg>
                </div>
                <p className="text-gray-500 mb-4">No collection steps yet</p>
                <button
                  onClick={openCreateModal}
                  className="text-indigo-600 hover:text-indigo-800 font-medium"
                >
                  Add your first step
                </button>
              </div>
            ) : (
              <DndContext
                sensors={sensors}
                collisionDetection={closestCenter}
                onDragEnd={handleDragEnd}
              >
                <SortableContext
                  items={fields.map((f) => f.id)}
                  strategy={verticalListSortingStrategy}
                >
                  {fields.map((field, index) => (
                    <SortableFieldItem
                      key={field.id}
                      field={field}
                      index={index}
                      onEdit={openEditModal}
                      onToggleActive={handleToggleActive}
                    />
                  ))}
                </SortableContext>
              </DndContext>
            )}
          </div>
        </div>
      </div>

      {/* Modal */}
      <FieldModal
        isOpen={modalOpen}
        field={editingField}
        fields={fields}
        onClose={closeModal}
        onSave={handleSave}
        onDelete={handleDelete}
      />
    </div>
  );
}
