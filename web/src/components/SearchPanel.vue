<script setup lang="ts">
import { ref } from 'vue'
import { callTool } from '../api/tools'
import { ApiError } from '../api/http'
import type { SearchHit, Selection } from '../types'

const emit = defineEmits<{ select: [selection: Selection] }>()

const text = ref('')
const hits = ref<SearchHit[]>([])
const loading = ref(false)
const error = ref('')
const searched = ref(false)

async function search(): Promise<void> {
  const query = text.value.trim()
  if (!query) return
  loading.value = true
  error.value = ''
  try {
    hits.value = await callTool<SearchHit[]>('search_kle', { text: query, limit: 10 })
    searched.value = true
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : 'Søgningen fejlede'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="panel" aria-label="Søg i KLE">
    <h2>Søg</h2>
    <form class="field-row" @submit.prevent="search">
      <input v-model="text" class="input" type="search" placeholder="Skriv et emne, fx byggetilladelse" />
      <button class="btn btn--primary" type="submit" :disabled="loading || !text.trim()">Søg</button>
    </form>

    <p v-if="error" class="error">{{ error }}</p>
    <p v-else-if="!searched" class="muted">Søg på et ord eller en sætning. Søgningen finder emner ud fra indholdsord.</p>
    <p v-else-if="hits.length === 0" class="muted">Ingen resultater. Prøv andre ord.</p>

    <ul v-if="hits.length" class="list-group">
      <li v-for="hit in hits" :key="`${hit.level}-${hit.number}`" class="list-group__item">
        <button
          class="list-group__button"
          @click="emit('select', { kind: hit.level as Selection['kind'], number: hit.number })"
        >
          <span class="list-group__title">{{ hit.number }} {{ hit.title }}</span>
          <span class="list-group__meta">{{ hit.level }}</span>
        </button>
      </li>
    </ul>
  </section>
</template>
