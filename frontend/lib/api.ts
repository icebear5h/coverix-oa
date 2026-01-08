const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Message {
  role: "user" | "assistant";
  content: string;
  timestamp?: string;
}

export interface ChatResponse {
  session_id: string;
  message: string;
  state: string;
  is_complete: boolean;
}

export interface Conversation {
  id: string;
  title: string | null;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface UserSession {
  id: string;
  state: string;
  current_field: string | null;
  conversation_count: number;
  active_conversation_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface SessionDetail {
  id: string;
  state: string;
  current_field: string | null;
  conversations: Conversation[];
  created_at: string;
  updated_at: string;
}

export async function startChat(userId: string): Promise<ChatResponse> {
  const response = await fetch(`${API_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": userId,
    },
    body: JSON.stringify({ message: "" }),
  });

  if (!response.ok) {
    throw new Error("Failed to start chat");
  }

  return response.json();
}

export async function sendMessage(
  sessionId: string,
  message: string,
  userId: string
): Promise<ChatResponse> {
  const response = await fetch(`${API_URL}/api/chat`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      "X-User-Id": userId,
    },
    body: JSON.stringify({
      session_id: sessionId,
      message: message,
    }),
  });

  if (!response.ok) {
    throw new Error("Failed to send message");
  }

  return response.json();
}

export async function getTranscript(
  sessionId: string
): Promise<{ messages: Message[] }> {
  const response = await fetch(`${API_URL}/api/session/${sessionId}/transcript`);

  if (!response.ok) {
    throw new Error("Failed to get transcript");
  }

  return response.json();
}

export async function getUserSessions(userId: string): Promise<UserSession[]> {
  const response = await fetch(`${API_URL}/api/sessions`, {
    headers: {
      "X-User-Id": userId,
    },
  });

  if (!response.ok) {
    throw new Error("Failed to get sessions");
  }

  return response.json();
}

export async function getSessionDetail(
  sessionId: string,
  userId: string
): Promise<SessionDetail> {
  const response = await fetch(`${API_URL}/api/sessions/${sessionId}`, {
    headers: {
      "X-User-Id": userId,
    },
  });

  if (!response.ok) {
    throw new Error("Failed to get session detail");
  }

  return response.json();
}

export async function getConversationMessages(
  sessionId: string,
  conversationId: string,
  userId: string
): Promise<{ conversation_id: string; messages: Message[] }> {
  const response = await fetch(
    `${API_URL}/api/sessions/${sessionId}/conversations/${conversationId}/messages`,
    {
      headers: {
        "X-User-Id": userId,
      },
    }
  );

  if (!response.ok) {
    throw new Error("Failed to get conversation messages");
  }

  return response.json();
}

export async function createConversation(
  sessionId: string,
  userId: string,
  title?: string
): Promise<{ conversation: Conversation; initial_message: string }> {
  const response = await fetch(
    `${API_URL}/api/sessions/${sessionId}/conversations`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-User-Id": userId,
      },
      body: JSON.stringify({ title }),
    }
  );

  if (!response.ok) {
    throw new Error("Failed to create conversation");
  }

  return response.json();
}
