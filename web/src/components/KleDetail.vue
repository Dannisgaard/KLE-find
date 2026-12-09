<script setup lang="ts">
import { ref, watch } from 'vue'
import { callTool } from '../api/tools'
import { ApiError } from '../api/http'
import type { Facet, Group, MainGroup, NamedRef, Selection, Topic } from '../types'

const props = defineProps<{ selection: Selection | null }>()
const emit = defineEmits<{ select: [selection: Selection] }>()

const topic = ref<Topic | null>(null)
const group = ref<Group | null>(null)
const mainGroup = ref<MainGroup | null>(null)
const facet = ref<Facet | null>(null)
const loading = ref(false)
const error = ref('')

function clearAll(): void {
  topic.value = null
  group.value = null
  mainGroup.value = null
  facet.value = null
}

async function load(selection: Selection): Promise<void> {
  clearAll()
  error.value = ''
  loading.value = true
  try {
    const args = { number: selection.number }
    if (selection.kind === 'topic') topic.value = await callTool<Topic>('get_topic', args)
    else if (selection.kind === 'group') group.value = await callTool<Group>('get_group', args)
    else if (selection.kind === 'main_group') mainGroup.value = await callTool<MainGroup>('get_main_group', args)
    else facet.value = await callTool<Facet>('get_facet', args)
  } catch (err) {
    error.value = err instanceof ApiError ? err.message : 'Detaljerne kunne ikke hentes'
  } finally {
    loading.value = false
  }
}

watch(
  () => props.selection,
  (selection) => {
    clearAll()
    error.value = ''
    if (selection) void load(selection)
  },
  { immediate: true },
)

const kindLabel: Record<Selection['kind'], string> = {
  main_group: 'Hovedgruppe',
  group: 'Gruppe',
  topic: 'Emne',
  facet: 'Facet',
}

function open(kind: Selection['kind'], ref: NamedRef): void {
  emit('select', { kind, number: ref.number })
}
</script>

<template>
  <section class="panel detail" :class="{ 'panel--dimmed': !selection }" aria-label="Detaljer">
    <h2>Detaljer</h2>
    <p v-if="!selection" class="muted">Vælg et KLE-nummer for at se detaljerne</p>
    <p v-else-if="loading" class="muted">Henter…</p>
    <p v-else-if="error" class="error">{{ error }}</p>

    <!-- Topic -->
    <template v-else-if="topic">
      <p class="detail__number">{{ kindLabel.topic }} {{ topic.number }}</p>
      <h3>{{ topic.title }}</h3>
      <p class="muted">
        <button class="link" @click="open('main_group', topic.main_group)">{{ topic.main_group.number }} {{ topic.main_group.title }}</button>
        ›
        <button class="link" @click="open('group', topic.group)">{{ topic.group.number }} {{ topic.group.title }}</button>
      </p>
      <dl>
        <template v-if="topic.guidance"><dt>Vejledning</dt><dd>{{ topic.guidance }}</dd></template>
        <template v-if="topic.preservation"><dt>Bevaring</dt><dd>{{ topic.preservation }}</dd></template>
        <template v-if="topic.deletion_rule"><dt>Slettefrist</dt><dd>{{ topic.deletion_rule }}</dd></template>
      </dl>
      <h4 v-if="topic.keywords.length">Stikord</h4>
      <ul v-if="topic.keywords.length" class="chips">
        <li v-for="keyword in topic.keywords" :key="keyword.position">{{ keyword.text }}</li>
      </ul>
      <h4 v-if="topic.sources.length">Retskilder</h4>
      <ul>
        <li v-for="source in topic.sources" :key="source.title + source.paragraph_or_chapter">
          <a v-if="source.url" :href="source.url" target="_blank" rel="noopener">{{ source.title }}</a>
          <span v-else>{{ source.title }}</span>
          <span v-if="source.paragraph_or_chapter"> · {{ source.paragraph_or_chapter }}</span>
        </li>
      </ul>
    </template>

    <!-- Group -->
    <template v-else-if="group">
      <p class="detail__number">{{ kindLabel.group }} {{ group.number }}</p>
      <h3>{{ group.title }}</h3>
      <p class="muted"><button class="link" @click="open('main_group', group.main_group)">{{ group.main_group.number }} {{ group.main_group.title }}</button></p>
      <dl>
        <template v-if="group.guidance"><dt>Vejledning</dt><dd>{{ group.guidance }}</dd></template>
      </dl>
      <h4>Emner ({{ group.topics.length }})</h4>
      <ul class="list-group">
        <li v-for="item in group.topics" :key="item.number" class="list-group__item">
          <button class="list-group__button" @click="open('topic', item)">
            <span class="list-group__title">{{ item.number }} {{ item.title }}</span>
          </button>
        </li>
      </ul>
    </template>

    <!-- Main group -->
    <template v-else-if="mainGroup">
      <p class="detail__number">{{ kindLabel.main_group }} {{ mainGroup.number }}</p>
      <h3>{{ mainGroup.title }}</h3>
      <dl>
        <template v-if="mainGroup.guidance"><dt>Vejledning</dt><dd>{{ mainGroup.guidance }}</dd></template>
      </dl>
      <h4>Grupper ({{ mainGroup.groups.length }})</h4>
      <ul class="list-group">
        <li v-for="item in mainGroup.groups" :key="item.number" class="list-group__item">
          <button class="list-group__button" @click="open('group', item)">
            <span class="list-group__title">{{ item.number }} {{ item.title }}</span>
          </button>
        </li>
      </ul>
    </template>

    <!-- Facet -->
    <template v-else-if="facet">
      <p class="detail__number">{{ kindLabel.facet }} {{ facet.number }}</p>
      <h3>{{ facet.title }}</h3>
      <p class="muted"><button class="link" @click="open('facet', { number: facet.category.number, title: facet.category.title })">{{ facet.category.number }} {{ facet.category.title }}</button></p>
      <dl>
        <template v-if="facet.guidance"><dt>Vejledning</dt><dd>{{ facet.guidance }}</dd></template>
        <template v-if="facet.preservation"><dt>Bevaring</dt><dd>{{ facet.preservation }}</dd></template>
      </dl>
      <h4 v-if="facet.keywords.length">Stikord</h4>
      <ul v-if="facet.keywords.length" class="chips">
        <li v-for="keyword in facet.keywords" :key="keyword.position">{{ keyword.text }}</li>
      </ul>
    </template>
  </section>
</template>
