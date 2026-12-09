<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { sendChat } from '../api/chat'
import { ApiError } from '../api/http'
import type { ChatContext, ChatMessage, Selection } from '../types'

const props = defineProps<{ context: ChatContext | null }>()
const emit = defineEmits<{ select: [selection: Selection] }>()

// Shown only after a suggestion has come back. A new suggestion starts a new conversation.
const open = ref(true)
const messages = ref<ChatMessage[]>([])
const input = ref('')
const loading = ref(false)
const error = ref('')
const log = ref<HTMLElement | null>(null)

watch(
  () => props.context,
  () => {
    messages.value = []
    error.value = ''
    open.value = true
  },
)

const canSend = computed(() => !loading.value && input.value.trim().length > 0 && props.context !== null)

async function send(): Promise<void> {
  const context = props.context
  const text = input.value.trim()
  if (!context || !text || loading.value) return

  messages.value.push({ role: 'user', content: text })
  input.value = ''
  loading.value = true
  error.value = ''
  await scrollToEnd()
  try {
    const reply = await sendChat(context, messages.value)
    messages.value.push({
      role: 'assistant',
      content: reply.reply,
      toolCalls: reply.tool_calls,
      kleNumbers: reply.kle_numbers,
    })
  } catch (err) {
    // The user's question stays in the log, so it can be asked again.
    error.value = err instanceof ApiError ? err.message : 'Chatten kunne ikke svare'
  } finally {
    loading.value = false
    await scrollToEnd()
  }
}

async function scrollToEnd(): Promise<void> {
  await nextTick()
  if (log.value) log.value.scrollTop = log.value.scrollHeight
}

function onKeydown(event: KeyboardEvent): void {
  // Enter sends. Shift+Enter makes a new line.
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    void send()
  }
}
</script>

<template>
  <section v-if="context" class="chat-box" :class="{ 'chat-box--closed': !open }" aria-label="Chat om forslagene">
    <header class="chat-box__head">
      <button class="chat-box__title" :aria-expanded="open" @click="open = !open">
        Chat om forslagene
      </button>
      <button class="chat-box__toggle" :aria-label="open ? 'Skjul chat' : 'Vis chat'" @click="open = !open">
        {{ open ? '–' : '+' }}
      </button>
    </header>

    <div v-if="open" class="chat-box__body">
      <div ref="log" class="chat-box__log">
        <!-- The case and the suggestions are the first thing in the chat. -->
        <div class="chat-box__context">
          <p class="chat-box__label">{{ context.sourceLabel }}</p>
          <pre class="chat-box__case">{{ context.caseText }}</pre>
          <p class="chat-box__label">Forslag</p>
          <ul class="chips">
            <li v-for="s in context.suggestions" :key="s.number">
              <button class="chip-button" @click="emit('select', { kind: 'topic', number: s.number })">
                {{ s.number }} {{ s.title }}
              </button>
            </li>
          </ul>
        </div>

        <div v-for="(message, index) in messages" :key="index" class="chat-box__message" :class="`chat-box__message--${message.role}`">
          <p class="chat-box__text">{{ message.content }}</p>
          <p v-if="message.toolCalls?.length" class="chat-box__tools muted">
            Søgte i KLE: {{ message.toolCalls.map((t) => (t.ok ? t.name : `${t.name} (fejlede)`)).join(', ') }}
          </p>
          <ul v-if="message.kleNumbers?.length" class="chips">
            <li v-for="number in message.kleNumbers" :key="number">
              <button class="chip-button" @click="emit('select', { kind: 'topic', number })">{{ number }}</button>
            </li>
          </ul>
        </div>

        <p v-if="loading" class="muted">Tænker…</p>
      </div>

      <p v-if="error" class="error">{{ error }}</p>

      <form class="chat-box__form" @submit.prevent="send">
        <textarea
          v-model="input"
          class="input"
          rows="2"
          placeholder="Spørg om et forslag, eller bed om et bedre nummer"
          :disabled="loading"
          @keydown="onKeydown"
        />
        <button class="btn btn--primary" type="submit" :disabled="!canSend">Send</button>
      </form>
    </div>
  </section>
</template>
