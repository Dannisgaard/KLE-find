<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { getLlmSummary, listLlmCalls } from '../api/llmLog'
import { ApiError } from '../api/http'
import type { LlmCall, LlmSummary } from '../types'

// Metadata only: when, what kind, how long and how many tokens. No case text is ever stored.
const logoUrl = '/logo.svg'
const summary = ref<LlmSummary | null>(null)
const calls = ref<LlmCall[]>([])
const loading = ref(false)
const error = ref('')

async function refresh(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [nextSummary, nextCalls] = await Promise.all([getLlmSummary(7), listLlmCalls(100)])
    summary.value = nextSummary
    calls.value = nextCalls
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : 'Loggen kunne ikke hentes'
  } finally {
    loading.value = false
  }
}

function formatTime(iso: string): string {
  return new Date(iso).toLocaleString('da-DK', { dateStyle: 'short', timeStyle: 'medium' })
}

function formatTokens(value: number | null): string {
  return value === null ? '–' : value.toLocaleString('da-DK')
}

const kindLabel: Record<LlmCall['kind'], string> = { rerank: 'Forslag', chat: 'Chat' }

onMounted(refresh)
</script>

<template>
  <header class="site-header">
    <a href="/" class="site-header__home" aria-label="Til KLE-Find">
      <img class="site-header__logo" :src="logoUrl" alt="Odense Kommune" />
    </a>
    <div class="site-header__center">
      <h1 class="site-header__title">LLM-log</h1>
      <div class="site-header__tagline">Hvad der er kaldt hos LLM'en, og hvad det kostede</div>
    </div>
    <span class="site-header__spacer" />
  </header>

  <main class="log-page">
    <div class="log-toolbar">
      <a href="/" class="link">← Til KLE-Find</a>
      <span class="status-bar__spacer" />
      <button class="btn" :disabled="loading" @click="refresh">{{ loading ? 'Henter…' : 'Opdater' }}</button>
    </div>

    <p v-if="error" class="error">{{ error }}</p>

    <section v-if="summary" class="log-summary" aria-label="Sammendrag de seneste 7 dage">
      <div class="log-tile"><span class="log-tile__value">{{ summary.calls }}</span><span class="log-tile__label">kald</span></div>
      <div class="log-tile"><span class="log-tile__value">{{ summary.errors }}</span><span class="log-tile__label">fejl</span></div>
      <div class="log-tile"><span class="log-tile__value">{{ formatTokens(summary.total_tokens) }}</span><span class="log-tile__label">tokens i alt</span></div>
      <div class="log-tile"><span class="log-tile__value">{{ formatTokens(summary.prompt_tokens) }}</span><span class="log-tile__label">tokens ind</span></div>
      <div class="log-tile"><span class="log-tile__value">{{ formatTokens(summary.completion_tokens) }}</span><span class="log-tile__label">tokens ud</span></div>
      <div class="log-tile"><span class="log-tile__value">{{ summary.average_duration_ms }} ms</span><span class="log-tile__label">gennemsnitlig tid</span></div>
    </section>
    <p v-if="summary" class="muted">Sammendraget dækker de seneste {{ summary.days }} dage. Tabellen viser de seneste 100 kald.</p>

    <div class="panel log-table-wrap">
      <p v-if="!loading && !error && calls.length === 0" class="muted">Ingen LLM-kald endnu.</p>
      <table v-if="calls.length" class="log-table">
        <thead>
          <tr>
            <th>Tidspunkt</th>
            <th>Type</th>
            <th>Model</th>
            <th class="num">Tid</th>
            <th class="num">Tokens ind</th>
            <th class="num">Tokens ud</th>
            <th class="num">Tokens i alt</th>
            <th>Status</th>
            <th>Detaljer</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="call in calls" :key="call.id" :class="{ 'log-row--error': call.status === 'error' }">
            <td>{{ formatTime(call.created_at) }}</td>
            <td>{{ kindLabel[call.kind] }}</td>
            <td>{{ call.model }}</td>
            <td class="num">{{ call.duration_ms }} ms</td>
            <td class="num">{{ formatTokens(call.prompt_tokens) }}</td>
            <td class="num">{{ formatTokens(call.completion_tokens) }}</td>
            <td class="num">{{ formatTokens(call.total_tokens) }}</td>
            <td>{{ call.status === 'ok' ? 'OK' : `Fejl (${call.error_type ?? 'ukendt'})` }}</td>
            <td>{{ call.detail }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </main>
</template>
