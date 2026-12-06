<template>
  <div class="login-page">
    <div class="login-card">
      <div class="brand">
        <div class="logo">🎧</div>
        <h1>客服后台登录</h1>
        <p>坐席工作台 · 数据看板</p>
      </div>

      <el-form
        ref="formRef"
        :model="form"
        :rules="rules"
        label-position="top"
        @submit.prevent="submit"
      >
        <el-form-item label="账号" prop="username">
          <el-input
            v-model="form.username"
            placeholder="请输入坐席账号"
            autocomplete="username"
            size="large"
            @keyup.enter="submit"
          />
        </el-form-item>

        <el-form-item label="密码" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            placeholder="请输入密码"
            autocomplete="current-password"
            size="large"
            @keyup.enter="submit"
          />
        </el-form-item>

        <el-button
          type="primary"
          size="large"
          class="submit-btn"
          :loading="loading"
          @click="submit"
        >
          登 录
        </el-button>
      </el-form>

      <div class="tip">
        默认账号由 .env 的 STAFF_USERNAME / STAFF_PASSWORD 配置
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ElMessage, type FormInstance, type FormRules } from 'element-plus'
import { authApi } from '@/api/auth'

const router = useRouter()
const route = useRoute()
const formRef = ref<FormInstance>()
const loading = ref(false)

const form = reactive({ username: '', password: '' })

const rules: FormRules = {
  username: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  password: [{ required: true, message: '请输入密码', trigger: 'blur' }],
}

async function submit() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  try {
    await authApi.login(form.username.trim(), form.password)
    ElMessage.success('登录成功')
    // 登录前想去的页面，登录后跳回去；没有则进坐席工作台
    const redirect = (route.query.redirect as string) || '/console'
    router.replace(redirect)
  } catch (e: any) {
    const detail = e?.response?.data?.detail
    ElMessage.error(detail || '登录失败，请检查账号密码')
  } finally {
    loading.value = false
  }
}
</script>

<style scoped>
.login-page {
  min-height: 100vh;
  display: flex;
  align-items: center;
  justify-content: center;
  background: linear-gradient(135deg, #eef2ff 0%, #f5f7fa 100%);
  padding: 24px;
}
.login-card {
  width: 100%;
  max-width: 400px;
  background: #fff;
  border-radius: 12px;
  padding: 36px 32px 28px;
  box-shadow: 0 10px 40px rgba(15, 23, 42, 0.08);
  border: 1px solid #e5e7eb;
}
.brand { text-align: center; margin-bottom: 28px; }
.logo { font-size: 40px; line-height: 1; }
.brand h1 { font-size: 20px; margin: 12px 0 6px; color: #111827; }
.brand p { font-size: 13px; color: #6b7280; margin: 0; }
.submit-btn { width: 100%; margin-top: 8px; }
.tip {
  margin-top: 18px;
  font-size: 12px;
  color: #9ca3af;
  text-align: center;
  line-height: 1.6;
}
</style>
