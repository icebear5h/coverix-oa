"use client";

import Link from "next/link";

export default function AdminPage() {
  return (
    <div className="min-h-screen bg-gray-50">
      {/* Header */}
      <header className="bg-white border-b border-gray-200 px-6 py-4">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <Link href="/" className="flex items-center gap-2">
            <div className="w-8 h-8 bg-indigo-600 rounded-lg flex items-center justify-center">
              <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
              </svg>
            </div>
            <span className="text-xl font-bold text-gray-900">Coverix Admin</span>
          </Link>
        </div>
      </header>

      <div className="max-w-5xl mx-auto px-6 py-12">
        <h1 className="text-3xl font-bold text-gray-900 mb-8">Admin Dashboard</h1>

        <div className="grid md:grid-cols-2 gap-6">
          {/* Collection Steps */}
          <Link
            href="/admin/fields"
            className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 hover:shadow-md transition-shadow"
          >
            <div className="w-12 h-12 bg-indigo-100 rounded-lg flex items-center justify-center mb-4">
              <svg className="w-6 h-6 text-indigo-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-3 7h3m-3 4h3m-6-4h.01M9 16h.01" />
              </svg>
            </div>
            <h2 className="text-lg font-semibold text-gray-900 mb-2">Collection Steps</h2>
            <p className="text-gray-600">
              Define what info the agent collects and how it asks for each piece. Drag to reorder.
            </p>
          </Link>

          {/* Conversations */}
          <Link
            href="/admin/conversations"
            className="bg-white rounded-xl shadow-sm border border-gray-200 p-6 hover:shadow-md transition-shadow"
          >
            <div className="w-12 h-12 bg-green-100 rounded-lg flex items-center justify-center mb-4">
              <svg className="w-6 h-6 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
              </svg>
            </div>
            <h2 className="text-lg font-semibold text-gray-900 mb-2">Conversations</h2>
            <p className="text-gray-600">
              View real-time transcripts, field progress, and conversation states.
            </p>
          </Link>
        </div>

        {/* Architecture Info */}
        <div className="mt-12 bg-white rounded-xl shadow-sm border border-gray-200 p-6">
          <h2 className="text-lg font-semibold text-gray-900 mb-4">Agent Architecture</h2>
          <div className="prose prose-sm text-gray-600">
            <p className="mb-4">
              The conversation agent follows a <strong>field protocol</strong> pattern:
            </p>
            <ul className="space-y-2">
              <li>
                <strong>FieldDefinitions</strong> - Define what to collect (key, label, prompt, type, validation, conditions)
              </li>
              <li>
                <strong>FieldProgress</strong> - Track per-session collection state (pending, collecting, completed, skipped)
              </li>
              <li>
                <strong>Messages</strong> - Store all user/assistant messages as live transcriptions
              </li>
              <li>
                <strong>Conditional Logic</strong> - Fields can have JSON conditions like {"{"}"field": "vehicle_use", "equals": "commuting"{"}"}
              </li>
              <li>
                <strong>Repeatable Groups</strong> - group_key allows multiple instances (e.g., multiple vehicles)
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
}
