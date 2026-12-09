<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { callTool } from '../api/tools'
import { ApiError } from '../api/http'
import type { Group, MainGroup, NamedRef, Selection } from '../types'

const emit = defineEmits<{ select: [selection: Selection] }>()

// Drill-down: main groups → groups → topics. Each step also shows its details on the right.
const mainGroups = ref<NamedRef[]>([])
const groups = ref<NamedRef[]>([])
const topics = ref<NamedRef[]>([])
const currentMain = ref<NamedRef | null>(null)
const currentGroup = ref<NamedRef | null>(null)
const loading = ref(false)
const error = ref('')

const items = computed<NamedRef[]>(() => {
  if (currentGroup.value) return topics.value
  if (currentMain.value) return groups.value
  return mainGroups.value
})

const heading = computed(() => {
  if (currentGroup.value) return `${currentGroup.value.number} ${currentGroup.value.title}`
  if (currentMain.value) return `${currentMain.value.number} ${currentMain.value.title}`
  return 'Hovedgrupper'
})

const itemKind = computed<Selection['kind']>(() => {
  if (currentGroup.value) return 'topic'
  if (currentMain.value) return 'group'
  return 'main_group'
})

async function run<T>(task: () => Promise<T>): Promise<T | undefined> {
  loading.value = true
  error.value = ''
  try {
    return await task()
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : 'Kunne ikke hente data'
    return undefined
  } finally {
    loading.value = false
  }
}

async function loadMainGroups(): Promise<void> {
  const result = await run(() => callTool<NamedRef[]>('list_main_groups', {}))
  if (result) mainGroups.value = result
}

async function open(item: NamedRef): Promise<void> {
  if (itemKind.value === 'main_group') {
    const main = await run(() => callTool<MainGroup>('get_main_group', { number: item.number }))
    if (!main) return
    currentMain.value = item
    groups.value = main.groups
    emit('select', { kind: 'main_group', number: item.number })
  } else if (itemKind.value === 'group') {
    const group = await run(() => callTool<Group>('get_group', { number: item.number }))
    if (!group) return
    currentGroup.value = item
    topics.value = group.topics
    emit('select', { kind: 'group', number: item.number })
  } else {
    emit('select', { kind: 'topic', number: item.number })
  }
}

function back(): void {
  if (currentGroup.value) {
    currentGroup.value = null
  } else if (currentMain.value) {
    currentMain.value = null
  }
}

onMounted(loadMainGroups)
</script>

<template>
  <section class="panel" aria-label="Gennemse KLE">
    <div class="browse-head">
      <button v-if="currentMain" class="btn" @click="back">‹ Tilbage</button>
      <h2>{{ heading }}</h2>
    </div>
    <p v-if="loading" class="muted">Henter…</p>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="!loading && !error && items.length === 0" class="muted">Ingen elementer her</p>
    <ul v-if="items.length" class="list-group">
      <li v-for="item in items" :key="item.number" class="list-group__item">
        <button class="list-group__button" @click="open(item)">
          <span class="list-group__title">{{ item.number }} {{ item.title }}</span>
        </button>
      </li>
    </ul>
  </section>
</template>
