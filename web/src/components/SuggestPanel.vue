<script setup lang="ts">
import { computed, ref } from 'vue'
import { callTool } from '../api/tools'
import { suggestFromDocument } from '../api/documents'
import { ApiError } from '../api/http'
import type { ChatContext, DocumentSuggestions, Selection, Suggestion, Suggestions } from '../types'

const emit = defineEmits<{ select: [selection: Selection]; result: [context: ChatContext] }>()

// Same limits as the back-end defaults (MAX_FILESIZE_MB, count 1-25, text 200 000 characters).
const MAX_FILE_BYTES = 10 * 1024 * 1024
const MAX_TEXT_LENGTH = 200_000
const ACCEPTED_TYPES = '.docx,.pdf,.txt,.md'

const mode = ref<'text' | 'document'>('text')
const text = ref('')
const file = ref<File | null>(null)
const count = ref(5)
const result = ref<Suggestions | null>(null)
const loading = ref(false)
const error = ref('')

const canSubmit = computed(() => {
  if (loading.value) return false
  if (mode.value === 'text') return text.value.trim().length > 0
  return file.value !== null
})

function onFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const chosen = input.files?.[0] ?? null
  error.value = ''
  if (chosen && chosen.size > MAX_FILE_BYTES) {
    error.value = 'Filen er større end 10 MB'
    file.value = null
    input.value = ''
    return
  }
  file.value = chosen
}

async function submit(): Promise<void> {
  loading.value = true
  error.value = ''
  result.value = null
  try {
    if (mode.value === 'text') {
      const answer = await callTool<Suggestions>('suggest_kle', { text: text.value, count: count.value })
      result.value = answer
      emit('result', {
        caseText: text.value,
        sourceLabel: 'Tekst',
        suggestions: answer.suggestions.map((s) => ({ number: s.number, title: s.title })),
      })
    } else if (file.value) {
      const answer: DocumentSuggestions = await suggestFromDocument(file.value, count.value)
      result.value = answer
      emit('result', {
        caseText: answer.case_text,
        sourceLabel: file.value.name,
        suggestions: answer.suggestions.map((s) => ({ number: s.number, title: s.title })),
      })
    }
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : 'Forslagene kunne ikke hentes'
  } finally {
    loading.value = false
  }
}

function open(suggestion: Suggestion): void {
  emit('select', { kind: 'topic', number: suggestion.number })
}
</script>

<template>
  <section class="panel" aria-label="Forslag">
    <h2>Forslag</h2>

    <div class="segmented" role="tablist">
      <button
        role="tab"
        :aria-selected="mode === 'text'"
        :class="{ active: mode === 'text' }"
        @click="mode = 'text'"
      >
        Tekst
      </button>
      <button
        role="tab"
        :aria-selected="mode === 'document'"
        :class="{ active: mode === 'document' }"
        @click="mode = 'document'"
      >
        Dokument
      </button>
    </div>

    <form @submit.prevent="submit">
      <template v-if="mode === 'text'">
        <label class="field-label" for="suggest-text">Sagens tekst, indsæt tekst her og få forslag til KLE emne nummer</label>
        <textarea
          id="suggest-text"
          v-model="text"
          class="input textarea"
          rows="10"
          :maxlength="MAX_TEXT_LENGTH"
          placeholder="Indsæt sagens tekst. CPR numre sendes ikke."
        />
        <small> Denne version bruger en offentlig LLM så indsæt ikke personhenførbare oplysninger  (såsom navne, CPR-numre, adresser eller følsomme data).</small>
      </template>

      <template v-else>
        <p><b>Upload dit dokument her og få forslag til KLE emne nummer</b></p>
        <label class="field-label" for="suggest-file">Dokument (.docx, .pdf, .txt eller .md, højst 10 MB)</label>
        <input id="suggest-file" type="file" :accept="ACCEPTED_TYPES" @change="onFileChange" />
        <p v-if="file" class="muted">{{ file.name }}</p>
        <br/><br/>
        <small> Denne version bruger en offentlig LLM så indsæt ikke personhenførbare oplysninger  (såsom navne, CPR-numre, adresser eller følsomme data).</small>
      </template>

      <div class="field-row field-row--end">
        <label class="field-label" for="suggest-count">Antal</label>
        <input id="suggest-count" v-model.number="count" class="input input--small" type="number" min="1" max="25" />
        <span class="spacer" />
        <button class="btn btn--primary" type="submit" :disabled="!canSubmit">
          {{ loading ? 'Finder…' : 'Find forslag' }}
        </button>
      </div>
    </form>

    <p v-if="error" class="error">{{ error }}</p>

    <template v-if="result">
      <p class="muted source-note">
        {{ result.reranked ? 'Rangeret af AI' : 'Rangeret efter ord. AI-rangering er ikke tilgængelig.' }}
      </p>
      <p v-if="result.suggestions.length === 0" class="muted">Ingen forslag fundet</p>

      <ol class="suggestions">
        <li v-for="suggestion in result.suggestions" :key="suggestion.number" class="suggestion">
          <button class="suggestion__head" @click="open(suggestion)">
            <span class="suggestion__number">{{ suggestion.number }}</span>
            <span class="suggestion__title">{{ suggestion.title }}</span>
          </button>
          <p v-if="suggestion.reasoning" class="suggestion__reasoning">{{ suggestion.reasoning }}</p>
          <p class="suggestion__meta">
            <span v-if="suggestion.preservation">Bevaring: {{ suggestion.preservation }}</span>
            <span v-if="suggestion.deletion_rule"> · Slettefrist: {{ suggestion.deletion_rule }}</span>
          </p>
        </li>
      </ol>
    </template>
  </section>
</template>
