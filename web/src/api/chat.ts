import { request } from './http'
import type { ChatContext, ChatMessage, ChatReply } from '../types'

/** Sends the case, the shown suggestions and the conversation so far. The server checks every text for CPR. */
export function sendChat(context: ChatContext, messages: ChatMessage[]): Promise<ChatReply> {
  return request<ChatReply>('/api/v1/chat', {
    method: 'POST',
    body: JSON.stringify({
      case_text: context.caseText,
      suggestions: context.suggestions,
      messages: messages.map((m) => ({ role: m.role, content: m.content })),
    }),
  })
}
