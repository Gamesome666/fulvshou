<template>
	<view class="admin">
		<!-- 登录 -->
		<view v-if="!token" class="login-wrap">
			<view class="login-card">
				<text class="login-title">福禄寿 · 管理后台</text>
				<text class="login-sub">不同角色拥有不同菜单与权限</text>
				<input class="ipt" v-model="form.username" placeholder="管理员账号" />
				<input class="ipt" v-model="form.password" type="password" placeholder="密码" />
				<button class="btn primary" :loading="loading" @click="doLogin">登录</button>
				<text v-if="err" class="err">{{ err }}</text>
				<text class="hint">默认超级管理员：admin / admin123</text>
			</view>
		</view>

		<!-- 后台 -->
		<view v-else class="shell">
			<!-- 侧边栏，按角色权限渲染不同菜单 -->
			<view class="side">
				<view class="brand">🌸 小花管理</view>
				<view
					v-for="m in me.menus"
					:key="m.key"
					class="menu"
					:class="{ active: active === m.key }"
					@click="active = m.key"
				>
					<text class="ic">{{ m.icon }}</text>
					<text>{{ m.label }}</text>
				</view>
				<view class="side-foot">
					<text class="who">{{ me.username }}</text>
					<text class="role">{{ me.role_label }}</text>
					<text class="logout" @click="doLogout">退出登录</text>
				</view>
			</view>

			<!-- 内容区 -->
			<scroll-view class="content" scroll-y>
				<view class="page-title">{{ currentLabel }}</view>

				<!-- 概览 -->
				<view v-if="active === 'dashboard'">
					<view class="cards">
						<view class="card"><text class="num">{{ stat.user_count }}</text><text class="cap">用户总数</text></view>
						<view class="card"><text class="num">{{ stat.total_asks }}</text><text class="cap">累计提问</text></view>
						<view class="card"><text class="num">{{ me.permissions.length }}</text><text class="cap">我的权限数</text></view>
					</view>
					<view class="panel">
						<text class="panel-t">我的角色与权限</text>
						<text class="line">角色：{{ me.role_label }}（{{ me.role }}）</text>
						<text class="line">权限：{{ me.permissions.join('、') }}</text>
						<text class="line">可见菜单：{{ me.menus.map(m => m.label).join('、') }}</text>
					</view>
					<view class="panel">
						<text class="panel-t">年龄段分布</text>
						<view v-for="(v, k) in stat.age_bands" :key="k" class="bar-row">
							<text class="bar-k">{{ k }}</text>
							<view class="bar"><view class="bar-fill" :style="{ width: barWidth(v, maxAge) }"></view></view>
							<text class="bar-v">{{ v }}</text>
						</view>
					</view>
				</view>

				<!-- 用户画像 -->
				<view v-if="active === 'profiles'">
					<view class="panel" v-if="!profiles.length">暂无用户画像数据</view>
					<view v-for="p in profiles" :key="p.user_id" class="panel">
						<text class="panel-t">{{ p.user_id }} · {{ p.age ? p.age + '岁' : '年龄未知' }}</text>
						<text class="line">慢病：{{ (p.conditions || []).join('、') || '无' }}</text>
						<text class="line">方言：{{ p.dialect || '未记录' }} ｜ 地区：{{ p.region || '未记录' }}</text>
						<text class="line">关注：{{ (p.interests || []).join('、') || '无' }} ｜ 提问 {{ p.ask_count }} 次</text>
					</view>
				</view>

				<!-- 画像分析 -->
				<view v-if="active === 'analytics'">
					<view class="panel">
						<text class="panel-t">慢病分布</text>
						<view v-for="(v, k) in stat.conditions" :key="k" class="bar-row">
							<text class="bar-k">{{ k }}</text>
							<view class="bar"><view class="bar-fill" :style="{ width: barWidth(v, maxCond) }"></view></view>
							<text class="bar-v">{{ v }}</text>
						</view>
						<text v-if="!Object.keys(stat.conditions).length" class="line">暂无数据</text>
					</view>
					<view class="panel">
						<text class="panel-t">话题分布</text>
						<view v-for="(v, k) in stat.top_topics" :key="k" class="bar-row">
							<text class="bar-k">{{ k }}</text>
							<view class="bar"><view class="bar-fill" :style="{ width: barWidth(v, maxTopic) }"></view></view>
							<text class="bar-v">{{ v }}</text>
						</view>
						<text v-if="!Object.keys(stat.top_topics).length" class="line">暂无数据</text>
					</view>
				</view>

				<!-- 违禁词边界 -->
				<view v-if="active === 'moderation'">
					<view class="panel">
						<view class="row-between">
							<text class="panel-t">边界开关</text>
							<switch :checked="policy.enabled" @change="toggleEnabled" />
						</view>
						<text class="line">当前：{{ policy.enabled ? '已开启' : '已关闭' }}</text>
					</view>
					<view class="panel">
						<text class="panel-t">输入拦截词（{{ (policy.input_block || []).length }}）</text>
						<view class="chips">
							<view v-for="w in policy.input_block" :key="w" class="chip" @click="removeWord('input_block', w)">
								{{ w }} ✕
							</view>
						</view>
						<view class="add-row">
							<input class="ipt flex1" v-model="newInputWord" placeholder="新增输入拦截词" />
							<button class="btn small" @click="addWord('input_block', newInputWord)">添加</button>
						</view>
					</view>
					<view class="panel">
						<text class="panel-t">输出脱敏词（{{ (policy.output_block || []).length }}）</text>
						<view class="chips">
							<view v-for="w in policy.output_block" :key="w" class="chip" @click="removeWord('output_block', w)">
								{{ w }} ✕
							</view>
						</view>
						<view class="add-row">
							<input class="ipt flex1" v-model="newOutputWord" placeholder="新增输出脱敏词" />
							<button class="btn small" @click="addWord('output_block', newOutputWord)">添加</button>
						</view>
					</view>
					<view class="panel">
						<text class="panel-t">边界回复文案</text>
						<textarea class="ta" v-model="replyText" />
						<button class="btn small" @click="saveReply">保存回复</button>
					</view>
				</view>

				<!-- 账号管理 -->
				<view v-if="active === 'accounts'">
					<view class="panel">
						<text class="panel-t">新建账号</text>
						<view class="add-row">
							<input class="ipt flex1" v-model="newUser.username" placeholder="用户名" />
							<input class="ipt flex1" v-model="newUser.password" placeholder="密码" />
						</view>
						<view class="add-row">
							<view class="role-tabs">
								<view
									v-for="r in roleOptions"
									:key="r.value"
									class="role-tab"
									:class="{ on: newUser.role === r.value }"
									@click="newUser.role = r.value"
								>{{ r.label }}</view>
							</view>
							<button class="btn small" @click="createUser">创建</button>
						</view>
					</view>
					<view class="panel">
						<text class="panel-t">账号列表（{{ users.length }}）</text>
						<view v-for="u in users" :key="u.username" class="user-row">
							<view>
								<text class="line strong">{{ u.username }}</text>
								<text class="line small">{{ u.role_label }}（{{ u.role }}）</text>
							</view>
							<button v-if="u.username !== 'admin'" class="btn tiny danger" @click="deleteUser(u.username)">删除</button>
						</view>
					</view>
				</view>

				<view class="pad-bottom" />
			</scroll-view>
		</view>
	</view>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue';
import config from '../../utils/config.js';

const AGENT = config.AGENT_BASE_URL;
const token = ref('');
const me = ref({ menus: [], permissions: [], role_label: '', username: '' });
const active = ref('');
const loading = ref(false);
const err = ref('');
const form = ref({ username: '', password: '' });

const profiles = ref([]);
const stat = ref({ user_count: 0, total_asks: 0, conditions: {}, top_topics: {}, age_bands: {} });
const policy = ref({ enabled: true, input_block: [], output_block: [], boundary_reply: '' });
const replyText = ref('');
const newInputWord = ref('');
const newOutputWord = ref('');
const users = ref([]);
const roleOptions = [
	{ value: 'super_admin', label: '超级管理员' },
	{ value: 'analyst', label: '数据分析员' },
	{ value: 'moderator', label: '内容审核员' },
	{ value: 'user', label: '普通用户' },
];
const newUser = ref({ username: '', password: '', role: 'analyst' });

const currentLabel = computed(() => {
	const m = me.value.menus.find(x => x.key === active.value);
	return m ? m.label : '';
});
const maxAge = computed(() => Math.max(1, ...Object.values(stat.value.age_bands || {})));
const maxCond = computed(() => Math.max(1, ...Object.values(stat.value.conditions || {})));
const maxTopic = computed(() => Math.max(1, ...Object.values(stat.value.top_topics || {})));

function barWidth(v, max) {
	return Math.round((v / (max || 1)) * 100) + '%';
}

async function api(method, path, body) {
	const res = await new Promise((resolve) => {
		uni.request({
			url: AGENT + path,
			method,
			data: body || {},
			header: token.value ? { Authorization: 'Bearer ' + token.value } : {},
			success: (r) => resolve({ status: r.statusCode, data: r.data }),
			fail: (e) => resolve({ status: 0, data: { detail: '网络错误' } }),
		});
	});
	return res;
}

async function doLogin() {
	err.value = '';
	if (!form.value.username || !form.value.password) { err.value = '请输入账号和密码'; return; }
	loading.value = true;
	const r = await api('POST', '/api/admin/login', form.value);
	loading.value = false;
	if (r.status === 200 && r.data.code === 0) {
		token.value = r.data.token;
		me.value = { menus: r.data.menus, permissions: r.data.permissions, role_label: r.data.role_label, role: r.data.role, username: r.data.username };
		active.value = me.value.menus[0] ? me.value.menus[0].key : '';
		loadAll();
	} else {
		err.value = r.data.detail || '登录失败';
	}
}

function doLogout() {
	api('POST', '/api/admin/logout', {});
	token.value = '';
	active.value = '';
	me.value = { menus: [], permissions: [], role_label: '', username: '' };
}

function hasPerm(p) { return me.value.permissions.includes(p); }

async function loadAll() {
	if (hasPerm('profile:read')) {
		const r = await api('GET', '/api/admin/profiles');
		if (r.status === 200) profiles.value = r.data.profiles || [];
	}
	if (hasPerm('analytics:read')) {
		const r = await api('GET', '/api/admin/analytics');
		if (r.status === 200) stat.value = r.data;
	}
	if (hasPerm('moderation:read')) await loadModeration();
	if (hasPerm('user:manage')) await loadUsers();
}

async function loadModeration() {
	const r = await api('GET', '/api/admin/moderation');
	if (r.status === 200) { policy.value = r.data.policy; replyText.value = r.data.policy.boundary_reply || ''; }
}

async function toggleEnabled(e) {
	const enabled = e.detail.value;
	const r = await api('POST', '/api/admin/moderation/enabled', { enabled });
	if (r.status === 200) policy.value = r.data.policy;
}

async function addWord(field, word) {
	word = (word || '').trim();
	if (!word) return;
	const r = await api('POST', '/api/admin/moderation/words', { field, words: [word] });
	if (r.status === 200) { policy.value = r.data.policy; if (field === 'input_block') newInputWord.value = ''; else newOutputWord.value = ''; }
}

async function removeWord(field, word) {
	const r = await api('POST', '/api/admin/moderation/words/remove', { field, words: [word] });
	if (r.status === 200) policy.value = r.data.policy;
}

async function saveReply() {
	const r = await api('POST', '/api/admin/moderation/reply', { reply: replyText.value });
	if (r.status === 200) { policy.value = r.data.policy; uni.showToast({ title: '已保存', icon: 'success' }); }
}

async function loadUsers() {
	const r = await api('GET', '/api/admin/users');
	if (r.status === 200) users.value = r.data.users || [];
}

async function createUser() {
	if (!newUser.value.username || !newUser.value.password) { uni.showToast({ title: '请填写账号密码', icon: 'none' }); return; }
	const r = await api('POST', '/api/admin/users', newUser.value);
	if (r.status === 200) { uni.showToast({ title: '已创建', icon: 'success' }); newUser.value = { username: '', password: '', role: 'analyst' }; await loadUsers(); }
	else uni.showToast({ title: r.data.detail || '创建失败', icon: 'none' });
}

async function deleteUser(username) {
	const r = await api('DELETE', '/api/admin/users/' + username);
	if (r.status === 200) { await loadUsers(); }
	else uni.showToast({ title: r.data.detail || '删除失败', icon: 'none' });
}

onMounted(() => {});
</script>

<style lang="scss" scoped>
.admin { height: 100vh; background: #f3f4f6; }
.login-wrap { height: 100vh; display: flex; align-items: center; justify-content: center; }
.login-card { width: 620rpx; background: #fff; border-radius: 24rpx; padding: 48rpx; display: flex; flex-direction: column; box-shadow: 0 8rpx 40rpx rgba(0,0,0,0.08); }
.login-title { font-size: 40rpx; font-weight: 700; color: #233a58; }
.login-sub { font-size: 24rpx; color: #888; margin: 12rpx 0 36rpx; }
.ipt { height: 84rpx; border: 1rpx solid #e2e6ec; border-radius: 12rpx; padding: 0 24rpx; margin-bottom: 24rpx; font-size: 28rpx; background: #fafbfc; }
.btn { height: 84rpx; line-height: 84rpx; border-radius: 12rpx; font-size: 28rpx; background: #233a58; color: #fff; }
.btn.primary { background: #233a58; }
.btn.small { height: 68rpx; line-height: 68rpx; padding: 0 32rpx; font-size: 26rpx; }
.btn.tiny { height: 52rpx; line-height: 52rpx; padding: 0 24rpx; font-size: 22rpx; }
.btn.danger { background: #d9534f; }
.err { color: #d9534f; font-size: 24rpx; margin-top: 16rpx; text-align: center; }
.hint { color: #aaa; font-size: 22rpx; margin-top: 24rpx; text-align: center; }
.shell { display: flex; height: 100vh; }
.side { width: 320rpx; background: #233a58; display: flex; flex-direction: column; padding: 32rpx 0; }
.brand { color: #fff; font-size: 30rpx; font-weight: 700; padding: 0 32rpx 32rpx; }
.menu { color: #c7d2e0; padding: 26rpx 32rpx; font-size: 28rpx; display: flex; align-items: center; gap: 16rpx; }
.menu.active { background: rgba(255,255,255,0.12); color: #fff; border-left: 6rpx solid #6ea8fe; }
.ic { font-size: 30rpx; }
.side-foot { margin-top: auto; padding: 24rpx 32rpx; border-top: 1rpx solid rgba(255,255,255,0.1); display: flex; flex-direction: column; gap: 8rpx; }
.who { color: #fff; font-size: 28rpx; font-weight: 600; }
.role { color: #9fb2c9; font-size: 22rpx; }
.logout { color: #f0a5a2; font-size: 24rpx; margin-top: 12rpx; }
.content { flex: 1; padding: 32rpx; box-sizing: border-box; }
.page-title { font-size: 36rpx; font-weight: 700; color: #233a58; margin-bottom: 24rpx; }
.cards { display: flex; gap: 20rpx; margin-bottom: 24rpx; }
.card { flex: 1; background: #fff; border-radius: 16rpx; padding: 28rpx; display: flex; flex-direction: column; }
.num { font-size: 44rpx; font-weight: 700; color: #233a58; }
.cap { font-size: 22rpx; color: #888; margin-top: 8rpx; }
.panel { background: #fff; border-radius: 16rpx; padding: 28rpx; margin-bottom: 20rpx; }
.panel-t { font-size: 28rpx; font-weight: 700; color: #233a58; display: block; margin-bottom: 16rpx; }
.line { font-size: 26rpx; color: #555; display: block; line-height: 1.7; }
.line.strong { font-weight: 600; color: #233a58; }
.line.small { font-size: 22rpx; color: #999; }
.row-between { display: flex; justify-content: space-between; align-items: center; }
.bar-row { display: flex; align-items: center; gap: 16rpx; margin: 12rpx 0; }
.bar-k { width: 120rpx; font-size: 24rpx; color: #666; }
.bar { flex: 1; height: 24rpx; background: #eef1f5; border-radius: 12rpx; overflow: hidden; }
.bar-fill { height: 100%; background: linear-gradient(90deg,#6ea8fe,#233a58); border-radius: 12rpx; }
.bar-v { width: 60rpx; text-align: right; font-size: 24rpx; color: #233a58; }
.chips { display: flex; flex-wrap: wrap; gap: 14rpx; margin-bottom: 20rpx; }
.chip { background: #eef3fb; color: #233a58; padding: 10rpx 20rpx; border-radius: 999rpx; font-size: 24rpx; }
.add-row { display: flex; gap: 16rpx; align-items: center; margin-top: 12rpx; }
.flex1 { flex: 1; margin-bottom: 0; }
.ta { width: 100%; min-height: 160rpx; border: 1rpx solid #e2e6ec; border-radius: 12rpx; padding: 20rpx; font-size: 26rpx; background: #fafbfc; margin-bottom: 16rpx; box-sizing: border-box; }
.role-tabs { display: flex; gap: 12rpx; flex: 1; }
.role-tab { padding: 14rpx 24rpx; border-radius: 10rpx; background: #eef1f5; color: #555; font-size: 24rpx; }
.role-tab.on { background: #233a58; color: #fff; }
.user-row { display: flex; justify-content: space-between; align-items: center; padding: 20rpx 0; border-bottom: 1rpx solid #f0f2f5; }
.pad-bottom { height: 60rpx; }
</style>