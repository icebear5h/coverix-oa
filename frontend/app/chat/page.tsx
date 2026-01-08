"use client";

import { useSession, signOut } from "next-auth/react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useEffect, useState, useRef } from "react";
import {
  startChat,
  sendMessage,
  getUserSessions,
  getSessionDetail,
  getConversationMessages,
  createConversation,
  Message,
  UserSession,
  Conversation,
} from "@/lib/api";

export default function ChatPage() {
  const { data: session, status } = useSession();
  const router = useRouter();

  // Sessions & Conversations state
  const [sessions, setSessions] = useState<UserSession[]>([]);
  const [currentSessionId, setCurrentSessionId] = useState<string | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [currentConversationId, setCurrentConversationId] = useState<string | null>(null);

  // Messages state
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isComplete, setIsComplete] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (status === "unauthenticated") {
      router.push("/");
    }
  }, [status, router]);

  useEffect(() => {
    if (session?.user?.id) {
      loadSessions();
    }
  }, [session?.user?.id]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const loadSessions = async () => {
    if (!session?.user?.id) return;

    try {
      const userSessions = await getUserSessions(session.user.id);
      setSessions(userSessions);

      // If there's an existing session, load it
      if (userSessions.length > 0) {
        await selectSession(userSessions[0]);
      } else {
        // Start a new session
        await startNewSession();
      }
    } catch (error) {
      console.error("Failed to load sessions:", error);
      await startNewSession();
    }
  };

  const startNewSession = async () => {
    if (!session?.user?.id) return;

    setIsLoading(true);
    try {
      const response = await startChat(session.user.id);
      setCurrentSessionId(response.session_id);
      setMessages([{ role: "assistant", content: response.message }]);
      setIsComplete(response.is_complete);

      // Reload sessions to get the new one
      const userSessions = await getUserSessions(session.user.id);
      setSessions(userSessions);

      // Load the new session's conversations
      const detail = await getSessionDetail(response.session_id, session.user.id);
      setConversations(detail.conversations);
      if (detail.conversations.length > 0) {
        setCurrentConversationId(detail.conversations.find(c => c.is_active)?.id || detail.conversations[0].id);
      }
    } catch (error) {
      console.error("Failed to start chat:", error);
    } finally {
      setIsLoading(false);
    }
  };

  const selectSession = async (userSession: UserSession) => {
    if (!session?.user?.id) return;

    setCurrentSessionId(userSession.id);
    setIsComplete(userSession.state === "complete");

    try {
      const detail = await getSessionDetail(userSession.id, session.user.id);
      setConversations(detail.conversations);

      // Select the active conversation or the first one
      const activeConv = detail.conversations.find(c => c.is_active);
      if (activeConv) {
        await selectConversation(userSession.id, activeConv);
      } else if (detail.conversations.length > 0) {
        await selectConversation(userSession.id, detail.conversations[0]);
      } else {
        setMessages([]);
        setCurrentConversationId(null);
      }
    } catch (error) {
      console.error("Failed to load session:", error);
    }
  };

  const selectConversation = async (sessionId: string, conv: Conversation) => {
    if (!session?.user?.id) return;

    setCurrentConversationId(conv.id);

    try {
      const result = await getConversationMessages(sessionId, conv.id, session.user.id);
      setMessages(result.messages);
    } catch (error) {
      console.error("Failed to load conversation messages:", error);
    }
  };

  const startNewConversation = async () => {
    if (!session?.user?.id || !currentSessionId) return;

    setIsLoading(true);
    try {
      const result = await createConversation(currentSessionId, session.user.id);
      setCurrentConversationId(result.conversation.id);
      setMessages([{ role: "assistant", content: result.initial_message }]);

      // Reload conversations
      const detail = await getSessionDetail(currentSessionId, session.user.id);
      setConversations(detail.conversations);
    } catch (error) {
      console.error("Failed to create conversation:", error);
    } finally {
      setIsLoading(false);
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!input.trim() || !currentSessionId || !session?.user?.id || isLoading) return;

    const userMessage = input.trim();
    setInput("");
    setMessages((prev) => [...prev, { role: "user", content: userMessage }]);
    setIsLoading(true);

    try {
      const response = await sendMessage(currentSessionId, userMessage, session.user.id);
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: response.message },
      ]);
      setIsComplete(response.is_complete);
    } catch (error) {
      console.error("Failed to send message:", error);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: "Sorry, something went wrong. Please try again.",
        },
      ]);
    } finally {
      setIsLoading(false);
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

  const getConversationTitle = (conv: Conversation, index: number) => {
    if (conv.title) return conv.title;
    // Conversations are sorted newest-first, so reverse the numbering
    // so newest has highest number
    return `Conversation ${conversations.length - index}`;
  };

  if (status === "loading") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-white">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600"></div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      {/* Header */}
      <header className="bg-white border-b border-gray-200 px-4 py-3 shrink-0">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setSidebarOpen(!sidebarOpen)}
              className="p-2 text-gray-500 hover:text-gray-700 hover:bg-gray-100 rounded-lg transition-colors"
            >
              <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
              </svg>
            </button>
            <Link href="/" className="flex items-center gap-2">
              <div className="w-8 h-8 bg-indigo-600 rounded-lg flex items-center justify-center">
                <svg
                  className="w-5 h-5 text-white"
                  fill="none"
                  stroke="currentColor"
                  viewBox="0 0 24 24"
                >
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth={2}
                    d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z"
                  />
                </svg>
              </div>
              <span className="text-xl font-bold text-gray-900">Coverix</span>
            </Link>
          </div>
          <div className="flex items-center gap-4">
            <Link
              href="/admin"
              className="text-sm text-gray-600 hover:text-gray-900 transition-colors"
            >
              Admin
            </Link>
            {session?.user?.image && (
              <img
                src={session.user.image}
                alt=""
                className="w-8 h-8 rounded-full"
              />
            )}
            <span className="text-sm text-gray-600 hidden sm:block">{session?.user?.name}</span>
            <button
              onClick={() => signOut({ callbackUrl: "/" })}
              className="text-sm text-gray-500 hover:text-gray-700"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <div className="flex-1 flex overflow-hidden">
        {/* Sidebar */}
        <div className={`${sidebarOpen ? "w-64" : "w-0"} bg-white border-r border-gray-200 flex flex-col transition-all duration-200 overflow-hidden shrink-0`}>
          {/* New Conversation Button */}
          <div className="p-3 border-b border-gray-100">
            <button
              onClick={startNewConversation}
              disabled={!currentSessionId || isLoading}
              className="w-full flex items-center justify-center gap-2 px-3 py-2.5 bg-indigo-600 text-white text-sm font-medium rounded-lg hover:bg-indigo-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
              </svg>
              New Conversation
            </button>
          </div>

          {/* Conversations List */}
          <div className="flex-1 overflow-y-auto [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
            {conversations.length === 0 ? (
              <div className="px-4 py-8 text-center">
                <p className="text-sm text-gray-500">No conversations yet</p>
              </div>
            ) : (
              <div className="p-2 space-y-1">
                {conversations.map((conv, index) => (
                  <button
                    key={conv.id}
                    onClick={() => currentSessionId && selectConversation(currentSessionId, conv)}
                    className={`w-full px-3 py-2.5 text-left rounded-lg transition-colors ${
                      currentConversationId === conv.id
                        ? "bg-indigo-50 border border-indigo-200"
                        : "hover:bg-gray-50 border border-transparent"
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <svg className={`w-4 h-4 shrink-0 ${currentConversationId === conv.id ? "text-indigo-600" : "text-gray-400"}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                      </svg>
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center justify-between gap-2">
                          <span className={`text-sm truncate ${currentConversationId === conv.id ? "font-medium text-indigo-900" : "text-gray-700"}`}>
                            {getConversationTitle(conv, index)}
                          </span>
                        </div>
                        <span className="text-xs text-gray-400">
                          {formatTime(conv.updated_at)}
                        </span>
                      </div>
                      {conv.is_active && (
                        <span className="w-2 h-2 bg-green-500 rounded-full shrink-0" />
                      )}
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Session Selector (collapsed by default) */}
          {sessions.length > 1 && (
            <div className="border-t border-gray-200 p-3">
              <select
                value={currentSessionId || ""}
                onChange={(e) => {
                  const s = sessions.find(s => s.id === e.target.value);
                  if (s) selectSession(s);
                }}
                className="w-full text-xs border border-gray-200 rounded-lg px-2 py-1.5 bg-gray-50 text-gray-600"
              >
                {sessions.map((s, idx) => (
                  <option key={s.id} value={s.id}>
                    Session {idx + 1} - {s.state}
                  </option>
                ))}
              </select>
            </div>
          )}
        </div>

        {/* Chat Area */}
        <div className="flex-1 flex flex-col min-w-0 bg-white">
          {/* Intro Banner (shows when no messages yet) */}
          {messages.length === 0 && !isLoading && (
            <div className="p-6 border-b border-gray-100">
              <div className="text-center">
                <div className="w-16 h-16 bg-indigo-100 rounded-full flex items-center justify-center mx-auto mb-4">
                  <svg className="w-8 h-8 text-indigo-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M8 12h.01M12 12h.01M16 12h.01M21 12c0 4.418-4.03 8-9 8a9.863 9.863 0 01-4.255-.949L3 20l1.395-3.72C3.512 15.042 3 13.574 3 12c0-4.418 4.03-8 9-8s9 3.582 9 8z" />
                  </svg>
                </div>
                <h2 className="text-xl font-semibold text-gray-900 mb-2">Starting your application...</h2>
                <p className="text-gray-600 max-w-md mx-auto">
                  Our AI assistant will guide you through the process step by step.
                </p>
              </div>
            </div>
          )}

          {/* Messages */}
          <div className="flex-1 overflow-y-auto p-4 space-y-4 [&::-webkit-scrollbar]:hidden [-ms-overflow-style:none] [scrollbar-width:none]">
            {/* Welcome banner when chat starts */}
            {messages.length > 0 && messages.length <= 2 && (
              <div className="bg-gradient-to-r from-indigo-50 to-purple-50 rounded-xl p-4 mb-4 max-w-3xl mx-auto">
                <p className="text-sm text-indigo-800">
                  <strong>Welcome!</strong> I'll help you get an auto insurance quote. Just answer my questions
                  naturally - no need for formal responses. This usually takes about 3-5 minutes.
                </p>
              </div>
            )}

            <div className="max-w-3xl mx-auto space-y-4">
              {messages.map((message, index) => (
                <div
                  key={index}
                  className={`flex ${
                    message.role === "user" ? "justify-end" : "justify-start"
                  }`}
                >
                  {message.role === "assistant" && (
                    <div className="w-8 h-8 bg-indigo-600 rounded-full flex items-center justify-center mr-2 shrink-0">
                      <svg className="w-4 h-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                      </svg>
                    </div>
                  )}
                  <div
                    className={`max-w-[75%] rounded-2xl px-4 py-3 ${
                      message.role === "user"
                        ? "bg-indigo-600 text-white"
                        : "bg-gray-100 text-gray-900"
                    }`}
                  >
                    <p className="whitespace-pre-wrap">{message.content}</p>
                  </div>
                </div>
              ))}

              {isLoading && (
                <div className="flex justify-start">
                  <div className="w-8 h-8 bg-indigo-600 rounded-full flex items-center justify-center mr-2 shrink-0">
                    <svg className="w-4 h-4 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m5.618-4.016A11.955 11.955 0 0112 2.944a11.955 11.955 0 01-8.618 3.04A12.02 12.02 0 003 9c0 5.591 3.824 10.29 9 11.622 5.176-1.332 9-6.03 9-11.622 0-1.042-.133-2.052-.382-3.016z" />
                    </svg>
                  </div>
                  <div className="bg-gray-100 rounded-2xl px-4 py-3">
                    <div className="flex gap-1">
                      <span className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"></span>
                      <span
                        className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                        style={{ animationDelay: "0.1s" }}
                      ></span>
                      <span
                        className="w-2 h-2 bg-gray-400 rounded-full animate-bounce"
                        style={{ animationDelay: "0.2s" }}
                      ></span>
                    </div>
                  </div>
                </div>
              )}

              {isComplete && (
                <div className="text-center py-6">
                  <div className="inline-flex flex-col items-center gap-3 bg-green-50 border border-green-200 px-6 py-4 rounded-xl">
                    <div className="w-12 h-12 bg-green-100 rounded-full flex items-center justify-center">
                      <svg className="w-6 h-6 text-green-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                      </svg>
                    </div>
                    <div>
                      <p className="font-semibold text-green-800">Application Complete!</p>
                      <p className="text-sm text-green-600">We'll be in touch with your quote shortly.</p>
                    </div>
                  </div>
                </div>
              )}
            </div>

            <div ref={messagesEndRef} />
          </div>

          {/* Input */}
          <div className="border-t border-gray-200 bg-white p-4 shrink-0">
            <form onSubmit={handleSubmit} className="flex gap-3 max-w-3xl mx-auto">
              <input
                type="text"
                value={input}
                onChange={(e) => setInput(e.target.value)}
                placeholder={isComplete ? "Application complete" : "Type your response..."}
                disabled={isLoading || isComplete}
                className="flex-1 rounded-xl border border-gray-300 px-4 py-3 focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-transparent disabled:bg-gray-100 disabled:cursor-not-allowed"
              />
              <button
                type="submit"
                disabled={isLoading || isComplete || !input.trim()}
                className="bg-indigo-600 text-white rounded-xl px-6 py-3 font-medium hover:bg-indigo-700 transition-colors disabled:opacity-50 disabled:cursor-not-allowed flex items-center gap-2"
              >
                <span>Send</span>
                <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M14 5l7 7m0 0l-7 7m7-7H3" />
                </svg>
              </button>
            </form>
            <p className="text-xs text-gray-400 text-center mt-2">
              Your responses are encrypted and secure
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}
