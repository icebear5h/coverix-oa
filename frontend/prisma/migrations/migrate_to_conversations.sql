-- Migration: Add conversations table and migrate messages from session_id to conversation_id

-- Step 1: Create the conversations table
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES chat_sessions(id) ON DELETE CASCADE,
    title TEXT,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP(3) NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Create indexes
CREATE INDEX IF NOT EXISTS conversations_session_id_is_active_idx ON conversations(session_id, is_active);
CREATE INDEX IF NOT EXISTS conversations_session_id_created_at_idx ON conversations(session_id, created_at DESC);

-- Step 2: Create a conversation for each existing session that has messages
INSERT INTO conversations (id, session_id, is_active, created_at, updated_at)
SELECT
    REPLACE(gen_random_uuid()::text, '-', '') AS id,
    session_id,
    true,
    MIN(created_at),
    MAX(created_at)
FROM messages
GROUP BY session_id
ON CONFLICT DO NOTHING;

-- Step 3: Add conversation_id column to messages (nullable first)
ALTER TABLE messages ADD COLUMN IF NOT EXISTS conversation_id TEXT;

-- Step 4: Update messages to point to the conversations
UPDATE messages m
SET conversation_id = c.id
FROM conversations c
WHERE m.session_id = c.session_id AND m.conversation_id IS NULL;

-- Step 5: Drop the session_id column and add NOT NULL constraint
ALTER TABLE messages DROP COLUMN IF EXISTS session_id;
ALTER TABLE messages ALTER COLUMN conversation_id SET NOT NULL;

-- Step 6: Add foreign key and index
ALTER TABLE messages ADD CONSTRAINT messages_conversation_id_fkey
    FOREIGN KEY (conversation_id) REFERENCES conversations(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS messages_conversation_id_created_at_idx ON messages(conversation_id, created_at);
