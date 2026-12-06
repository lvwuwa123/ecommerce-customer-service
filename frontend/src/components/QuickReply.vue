<template>
  <div class="quick-reply" v-if="replies.length">
    <el-button
      v-for="(r, i) in replies"
      :key="i"
      size="small"
      round
      @click="$emit('select', r)"
    >
      {{ r }}
    </el-button>
  </div>
</template>

<script setup lang="ts">
defineProps<{ replies: string[] }>()
defineEmits<{ select: [value: string] }>()
</script>

<style scoped>
.quick-reply {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 4px 16px 8px;
}
</style>
