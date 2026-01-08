"use client";

import { useState, useEffect, useRef } from "react";
import Link from "next/link";

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

interface ConversationSummary {
  id: string;
  user_id: string;
  user_name: string | null;
  user_email: string | null;
  state: string;
  current_field: string | null;
  created_at: string;
  updated_at: string;
}

interface Message {
  role: "user" | "assistant";
  content: string;
  timestamp: string | null;
}

interface FieldProgress {
  id: string;
  field_key: string;
  field_label: string;
  value: string | null;
  status: string;
  attempts: number;
  group_index: number;
}

interface ConversationDetail {
  session_id: string;
  user_id: string;
  state: string;
  current_field: string | null;
  messages: Message[];
  field_progress: FieldProgress[];
  created_at: string;
  updated_at: string;
}

export default function AdminConversationsPage() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [selectedConversation, setSelectedConversation] = useState<ConversationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [autoRefresh, setAutoRefresh] = useState(false);
  const [showFieldProgress, setShowFieldProgress] = useState(false);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    fetchConversations();
  }, []);

  useEffect(() => {
    if (!autoRefresh || !selectedConversation) return;
    const interval = setInterval(() => {
      fetchConversationDetail(selectedConversation.session_id);
    }, 2000);
    return () => clearInterval(interval);
  }, [autoRefresh, selectedConversation?.session_id]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [selectedConversation?.messages]);

  const fetchConversations = async () => {
    try {
      const res = await fetch(`${API_URL}/api/admin/sessions`);
      if (!res.ok) throw new Error("Failed to fetch conversations");
      const data = await res.json();
      setConversations(data);
    } catch (err) {
      console.error("Failed to load conversations:", err);
    } finally {
      setLoading(false);
    }
  };

  const fetchConversationDetail = async (conversationId: string) => {
    setDetailLoading(true);
    try {
      const res = await fetch(`${API_URL}/api/admin/sessions/${conversationId}`);
      if (!res.ok) throw new Error("Failed to fetch conversation detail");
      const data = await res.json();
      setSelectedConversation(data);
    } catch (err) {
      console.error("Failed to load conversation detail:", err);
    } finally {
      setDetailLoading(false);
    }
  };

  const formatTime = (dateStr: string) => {
    const date = new Date(dateStr);
    const now = new Date();
    const diffDays = Math.floor((now.getTime() - date.getTime()) / (1000 * 60 * 60 * 24));

    if (diffDays === 0) {
      return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
    } else if (diffDays === 1) {
      return "Yesterday";
    } else if (diffDays < 7) {
      return date.toLocaleDateString([], { weekday: "short" });
    }
    return date.toLocaleDateString([], { month: "short", day: "numeric" });
  };

  const getConversationTitle = (conv: ConversationSummary) => {
    if (conv.user_name) return conv.user_name;
    if (conv.user_email) return conv.user_email.split("@")[0];
    return `Conversation`;
  };

  const getStateColor = (state: string) => {
    switch (state) {
      case "complete": return "bg-green-500";
      case "awaiting_human": return "bg-orange-500";
      default: return "bg-yellow-500";
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-gray-50 flex items-center justify-center">
        <div className="animate-spin rounded-full h-8 w-8 border-2 border-gray-300 border-t-indigo-600"></div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      {/* Header - matching fields page */}
      <header className="bg-white border-b border-gray-200 sticky top-0 z-10">
        <div className="max-w-7xl mx-auto px-6 h-16 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <Link href="/admin" className="flex items-center gap-2">
              <div className="w-8 h-8 bg-indigo-600 rounded-lg flex items-center justify-center">
                <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                </svg>
              </div>
              <span className="text-xl font-bold text-gray-900">Coverix Admin</span>
            </Link>
            <span className="text-gray-400">/</span>
            <span className="text-gray-600">Sessions</span>
          </div>
          <div className="flex items-center gap-4">
            <Link href="/admin/fields" className="text-sm text-gray-600 hover:text-gray-900">
              Collection Steps
            </Link>
            <Link href="/admin/flow" className="text-sm text-gray-600 hover:text-gray-900">
              Agent Flow
            </Link>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <div className="flex-1 flex overflow-hidden">
        {/* Sidebar */}
        <div className="w-72 bg-white border-r border-gray-200 flex flex-col">
          {/* Sidebar Header */}
          <div className="p-4 border-b border-gray-100">
            <div className="flex items-center justify-between">
              <span className="text-sm font-medium text-gray-900">
                Sessions ({conversations.length})
              </span>
              <button
                onClick={fetchConversations}
                className="p-1.5 text-gray-400 hover:text-gray-600 hover:bg-gray-100 rounded transition-colors"
                title="Refresh"
              >
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
                </svg>
              </button>
            </div>
          </div>

          {/* Conversations List - hidden scrollbar */}
          <div className="flex-1 overflow-y-auto [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
            {conversations.length === 0 ? (
              <div className="px-4 py-12 text-center">
                <div className="w-12 h-12 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-3">
                  <svg className="w-6 h-6 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                  </svg>
                </div>
                <p className="text-sm text-gray-500">No sessions yet</p>
              </div>
            ) : (
              <div className="p-2 space-y-1">
                {conversations.map((conv) => (
                  <button
                    key={conv.id}
                    onClick={() => fetchConversationDetail(conv.id)}
                    className={`w-full px-3 py-3 text-left rounded-lg transition-colors ${
                      selectedConversation?.session_id === conv.id
                        ? "bg-indigo-50 border border-indigo-200"
                        : "hover:bg-gray-50 border border-transparent"
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div className={`w-2 h-2 rounded-full shrink-0 ${getStateColor(conv.state)}`} />
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-sm font-medium text-gray-900 truncate">
                            {getConversationTitle(conv)}
                          </span>
                          <span className="text-xs text-gray-400 shrink-0">
                            {formatTime(conv.updated_at)}
                          </span>
                        </div>
                        <p className="text-xs text-gray-500 truncate mt-0.5">
                          {conv.current_field ? `Collecting: ${conv.current_field}` : conv.state}
                        </p>
                      </div>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Chat Area */}
        <div className="flex-1 flex flex-col min-w-0 bg-gray-50">
          {selectedConversation ? (
            <>
              {/* Chat Header */}
              <div className="h-14 bg-white border-b border-gray-200 flex items-center justify-between px-6">
                <div className="flex items-center gap-3">
                  <div>
                    <h1 className="text-sm font-medium text-gray-900">
                      {getConversationTitle(conversations.find(c => c.id === selectedConversation.session_id) || {} as ConversationSummary)}
                    </h1>
                    <div className="flex items-center gap-2 text-xs text-gray-500">
                      <span className={`w-1.5 h-1.5 rounded-full ${getStateColor(selectedConversation.state)}`} />
                      <span className="capitalize">{selectedConversation.state.replace("_", " ")}</span>
                      {selectedConversation.current_field && (
                        <>
                          <span className="text-gray-300">|</span>
                          <span>Field: {selectedConversation.current_field}</span>
                        </>
                      )}
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <button
                    onClick={() => setShowFieldProgress(!showFieldProgress)}
                    className={`px-3 py-1.5 text-sm rounded-lg transition-colors flex items-center gap-2 ${
                      showFieldProgress
                        ? "bg-indigo-600 text-white"
                        : "bg-gray-100 text-gray-600 hover:bg-gray-200"
                    }`}
                  >
                    <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
                    </svg>
                    Progress
                  </button>
                  <label className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-gray-100 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={autoRefresh}
                      onChange={(e) => setAutoRefresh(e.target.checked)}
                      className="w-3.5 h-3.5 rounded border-gray-300 text-indigo-600 focus:ring-indigo-500"
                    />
                    <span className="text-sm text-gray-600">Live</span>
                  </label>
                  {detailLoading && (
                    <div className="animate-spin rounded-full h-4 w-4 border-2 border-gray-300 border-t-indigo-600"></div>
                  )}
                </div>
              </div>

              <div className="flex-1 flex min-h-0 overflow-hidden">
                {/* Messages Area - hidden scrollbar */}
                <div className="flex-1 overflow-y-auto [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
                  <div className="max-w-3xl mx-auto py-6 px-4 space-y-6">
                    {selectedConversation.messages.length === 0 ? (
                      <div className="text-center py-20">
                        <div className="w-12 h-12 bg-gray-100 rounded-full flex items-center justify-center mx-auto mb-4">
                          <svg className="w-6 h-6 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                          </svg>
                        </div>
                        <p className="text-gray-500">No messages yet</p>
                      </div>
                    ) : (
                      selectedConversation.messages.map((msg, idx) => (
                        <div key={idx} className={`flex gap-4 ${msg.role === "user" ? "flex-row-reverse" : ""}`}>
                          {/* Avatar */}
                          <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${
                            msg.role === "user"
                              ? "bg-indigo-600"
                              : "bg-gradient-to-br from-green-500 to-teal-600"
                          }`}>
                            {msg.role === "user" ? (
                              <svg className="w-4 h-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z" />
                              </svg>
                            ) : (
                              <svg className="w-4 h-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                              </svg>
                            )}
                          </div>
                          {/* Message */}
                          <div className={`flex-1 max-w-[85%] ${msg.role === "user" ? "text-right" : ""}`}>
                            <div className="flex items-center gap-2 mb-1">
                              <span className={`text-xs font-medium ${msg.role === "user" ? "text-indigo-600 ml-auto" : "text-green-600"}`}>
                                {msg.role === "user" ? "User" : "Coverix"}
                              </span>
                              {msg.timestamp && (
                                <span className="text-xs text-gray-400">
                                  {new Date(msg.timestamp).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
                                </span>
                              )}
                            </div>
                            <div className={`inline-block px-4 py-3 rounded-2xl ${
                              msg.role === "user"
                                ? "bg-indigo-600 text-white rounded-br-md"
                                : "bg-white text-gray-900 border border-gray-200 rounded-bl-md shadow-sm"
                            }`}>
                              <p className="text-sm whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                            </div>
                          </div>
                        </div>
                      ))
                    )}
                    <div ref={messagesEndRef} />
                  </div>
                </div>

                {/* Field Progress Panel */}
                {showFieldProgress && (
                  <div className="w-72 border-l border-gray-200 bg-white overflow-y-auto [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
                    <div className="p-4">
                      <h3 className="text-sm font-medium text-gray-900 mb-3">Field Progress</h3>
                      <div className="space-y-2">
                        {selectedConversation.field_progress.map((fp) => (
                          <div
                            key={fp.id}
                            className={`p-3 rounded-lg border ${
                              fp.status === "completed"
                                ? "bg-green-50 border-green-200"
                                : fp.status === "collecting"
                                ? "bg-yellow-50 border-yellow-200"
                                : "bg-gray-50 border-gray-200"
                            }`}
                          >
                            <div className="flex items-start gap-2">
                              <div className={`mt-0.5 w-4 h-4 rounded-full flex items-center justify-center shrink-0 ${
                                fp.status === "completed"
                                  ? "bg-green-500"
                                  : fp.status === "collecting"
                                  ? "bg-yellow-500"
                                  : "bg-gray-300"
                              }`}>
                                {fp.status === "completed" ? (
                                  <svg className="w-2.5 h-2.5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={3} d="M5 13l4 4L19 7" />
                                  </svg>
                                ) : fp.status === "collecting" ? (
                                  <div className="w-1.5 h-1.5 bg-white rounded-full animate-pulse" />
                                ) : (
                                  <div className="w-1.5 h-1.5 bg-white rounded-full" />
                                )}
                              </div>
                              <div className="flex-1 min-w-0">
                                <div className="flex items-center gap-1">
                                  <span className="text-xs font-medium text-gray-900">{fp.field_label}</span>
                                  {fp.group_index > 0 && (
                                    <span className="text-xs text-purple-600">#{fp.group_index + 1}</span>
                                  )}
                                </div>
                                {fp.value && (
                                  <p className="text-xs text-gray-500 truncate mt-0.5">{fp.value}</p>
                                )}
                              </div>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}
              </div>
            </>
          ) : (
            /* Empty State */
            <div className="flex-1 flex items-center justify-center">
              <div className="text-center">
                <div className="w-16 h-16 bg-gray-100 rounded-2xl flex items-center justify-center mx-auto mb-4">
                  <svg className="w-8 h-8 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                  </svg>
                </div>
                <h2 className="text-xl font-medium text-gray-900 mb-2">Select a Session</h2>
                <p className="text-gray-500 text-sm max-w-sm">
                  Choose a session from the sidebar to view the transcript and field progress.
                </p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
