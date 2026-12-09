<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { callTool } from '../api/tools'
import { ApiError } from '../api/http'
import type { FacetCategory, Selection } from '../types'

const emit = defineEmits<{ select: [selection: Selection] }>()

const categories = ref<FacetCategory[]>([])
const error = ref('')
const loading = ref(false)

onMounted(async () => {
  loading.value = true
  try {
    categories.value = await callTool<FacetCategory[]>('list_facet_categories', {})
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : 'Facetterne kunne ikke hentes'
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <section class="panel" aria-label="Facetter">
    <h2>Handlingsfaceter</h2>
    <p v-if="loading" class="muted">Henter…</p>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="!loading && !error && categories.length === 0" class="muted">Ingen facetter er indlæst. Opdater KLE.</p>
    <div v-for="category in categories" :key="category.number" class="facet-category">
      <h3>{{ category.number }} {{ category.title }}</h3>
      <ul class="list-group">
        <li v-for="facet in category.facets" :key="facet.number" class="list-group__item">
          <button class="list-group__button" @click="emit('select', { kind: 'facet', number: facet.number })">
            <span class="list-group__title">{{ facet.number }} {{ facet.title }}</span>
          </button>
        </li>
      </ul>
    </div>
  </section>
</template>
