<script setup>
import { ref, watch, onMounted, computed } from 'vue';
import { useStore } from '@/utils/store.js';

const store = useStore();

// 当前查看的指标类型
const currentType = ref('heartRate'); // heartRate | temperature
const timeRange = ref('day'); // day | week | month

// 实时数据
const currentValue = ref(72);
const avgValue = ref(72);
const unit = ref('BPM');
const history = ref([]);

// 指标配置
const metrics = {
  heartRate: { name: '心率', unit: 'BPM', icon: '/common/icon/heart.png', min: 40, max: 140, normalMin: 60, normalMax: 100 },
  temperature: { name: '体温', unit: '°C', icon: '/common/icon/temperature.png', min: 35, max: 40, normalMin: 36.0, normalMax: 37.3 },
};

const currentMetric = computed(() => metrics[currentType.value]);

// 计算平均值
function calcAvg() {
  if (history.value.length === 0) return;
  if (currentType.value === 'heartRate') {
    const sum = history.value.reduce((a, b) => a + b.heartRate, 0);
    avgValue.value = Math.round(sum / history.value.length);
  } else {
    const sum = history.value.reduce((a, b) => a + b.temperature, 0);
    avgValue.value = (sum / history.value.length).toFixed(1);
  }
}

// 切换指标
function switchMetric(type) {
  currentType.value = type;
  syncFromStore();
}

// 返回上一页
function goBack() {
  uni.navigateBack();
}

// 切换时间范围
function switchTimeRange(range) {
  timeRange.value = range;
  syncFromStore();
}

// 数值限制在范围内
function clamp(val, min, max) {
  return Math.min(Math.max(val, min), max);
}

// 数据同步：从 store 拷贝到本地 ref
function syncFromStore() {
  const data = store.state.deviceData;
  if (currentType.value === 'heartRate') {
    currentValue.value = data.heartRate;
    unit.value = 'BPM';
  } else {
    currentValue.value = data.temperature;
    unit.value = '°C';
  }
  history.value = [...store.state.history];
  calcAvg();
}

// 获取历史中最近 N 条
function getRecentHistory(n) {
  return history.value.slice(-n);
}

// 响应式监听 store 变化
watch(() => store.state.deviceData, () => {
  syncFromStore();
}, { deep: true });

watch(() => store.state.history, () => {
  syncFromStore();
}, { deep: true });

onMounted(() => {
  store.connectWebSocket();
  syncFromStore();
});
</script>

<template>
  <view class="detail-page">
    <!-- 顶部栏 -->
    <view class="top-bar">
      <view class="return-btn" @click="goBack">
        <uni-icons type="left" size="30"></uni-icons>
        <text>详情</text>
      </view>
      <view class="switch" @click="switchMetric(currentType === 'heartRate' ? 'temperature' : 'heartRate')">
        切换{{ currentType === 'heartRate' ? '体温' : '心率' }}
      </view>
    </view>

    <!-- 大数字展示 -->
    <view class="digital">
      <view class="icon-wrapper" :style="{ backgroundColor: currentType === 'heartRate' ? '#ffe5dc' : '#d8f2ed' }">
        <image class="icon" :src="currentMetric.icon"></image>
      </view>
      <view class="value">{{ currentValue }}</view>
      <view class="unit">{{ currentMetric.unit }}</view>
      <view class="average">平均: {{ avgValue }} {{ currentMetric.unit }}</view>
      <view class="normal-range">
        正常范围: {{ currentMetric.normalMin }}-{{ currentMetric.normalMax }} {{ currentMetric.unit }}
      </view>
    </view>

    <!-- 最近数据列表 -->
    <view class="recent-list">
      <view class="section-title">最近数据</view>
      <view class="list">
        <view class="list-item" v-for="(item, idx) in [...getRecentHistory(5)].reverse()" :key="idx">
          <view class="icon-wrapper" :style="{ backgroundColor: currentType === 'heartRate' ? '#ffe5dc' : '#d8f2ed' }">
            <image class="icon" :src="currentMetric.icon"></image>
          </view>
          <view class="data">
            <text class="data-value" v-if="currentType === 'heartRate'">{{ item.heartRate }}</text>
            <text class="data-value" v-else>{{ item.temperature }}</text>
            <text class="data-unit">{{ currentMetric.unit }}</text>
          </view>
          <view class="time">
            {{ new Date(item.timestamp).toLocaleTimeString() }}
          </view>
        </view>
      </view>
    </view>

    <!-- 简易趋势图 -->
    <view class="graph-section">
      <view class="section-title">趋势图</view>
      <view class="graph">
        <view class="graph-bars">
          <view
            v-for="(item, idx) in getRecentHistory(10)"
            :key="idx"
            class="bar-col"
          >
            <view
              class="bar"
              :style="{
                height: clamp(currentType === 'heartRate'
                  ? ((item.heartRate - currentMetric.min) / (currentMetric.max - currentMetric.min) * 100)
                  : ((item.temperature - currentMetric.min) / (currentMetric.max - currentMetric.min) * 100), 0, 100) + '%'
              }"
            ></view>
          </view>
        </view>
        <view class="graph-labels">
          <text class="label">较早</text>
          <text class="label">现在</text>
        </view>
      </view>
    </view>

    <!-- 时间范围切换 -->
    <view class="btn-group">
      <button
        :class="['btn', { active: timeRange === 'day' }]"
        hover-class="btn-hover"
        @click="switchTimeRange('day')"
      >一天</button>
      <button
        :class="['btn', { active: timeRange === 'week' }]"
        hover-class="btn-hover"
        @click="switchTimeRange('week')"
      >一周</button>
      <button
        :class="['btn', { active: timeRange === 'month' }]"
        hover-class="btn-hover"
        @click="switchTimeRange('month')"
      >一月</button>
    </view>
  </view>
</template>

<style lang="scss" scoped>
@import "/common/style/base-mixin.scss";
@import "/common/style/base-variable.scss";

.detail-page {
  margin: 0 30rpx;
}

.top-bar {
  height: 80rpx;
  display: flex;
  align-items: center;
  justify-content: space-between;

  .return-btn {
    display: flex;
    align-items: center;
    font-size: 32rpx;
  }

  .switch {
    font-size: 32rpx;
    color: #ff936e;
  }
}

.digital {
  padding: 60rpx 0;
  @include center;
  flex-direction: column;

  .icon-wrapper {
    width: 100rpx;
    height: 100rpx;
    border-radius: 50%;
    padding: 24rpx;
    @include center;

    .icon {
      width: 100%;
      height: 100%;
    }
  }

  .value {
    margin-top: 30rpx;
    font-size: 100rpx;
    font-weight: bold;
    color: #333;
  }

  .unit {
    font-size: 32rpx;
    color: #999;
    margin-top: -10rpx;
  }

  .average {
    font-size: 28rpx;
    color: #30BAA1;
    margin-top: 16rpx;
  }

  .normal-range {
    font-size: 24rpx;
    color: #ccc;
    margin-top: 8rpx;
  }
}

.section-title {
  font-size: 32rpx;
  font-weight: bold;
  color: #333;
  margin-bottom: 20rpx;
}

.recent-list {
  margin-top: 20rpx;

  .list {
    .list-item {
      display: flex;
      align-items: center;
      background-color: #fff;
      border-radius: 16rpx;
      padding: 24rpx;
      margin-bottom: 16rpx;

      .icon-wrapper {
        width: 64rpx;
        height: 64rpx;
        padding: 12rpx;
        border-radius: 50%;
        @include center;

        .icon {
          width: 100%;
          height: 100%;
        }
      }

      .data {
        flex: 1;
        padding-left: 24rpx;

        .data-value {
          font-size: 40rpx;
          font-weight: bold;
        }

        .data-unit {
          font-size: 24rpx;
          color: #999;
          margin-left: 8rpx;
        }
      }

      .time {
        font-size: 24rpx;
        color: #bbb;
      }
    }
  }
}

.graph-section {
  margin-top: 40rpx;

  .graph {
    background-color: #fff;
    border-radius: 20rpx;
    padding: 30rpx;

    .graph-bars {
      height: 300rpx;
      display: flex;
      align-items: flex-end;
      gap: 12rpx;

      .bar-col {
        flex: 1;
        height: 100%;
        display: flex;
        align-items: flex-end;

        .bar {
          width: 100%;
          background: linear-gradient(to top, #30BAA1, #7dd3c4);
          border-radius: 8rpx 8rpx 0 0;
          min-height: 20rpx;
          transition: height 0.5s;
        }
      }
    }

    .graph-labels {
      display: flex;
      justify-content: space-between;
      margin-top: 12rpx;

      .label {
        font-size: 24rpx;
        color: #ccc;
      }
    }
  }
}

.btn-group {
  display: flex;
  margin-top: 40rpx;
  padding-bottom: 40rpx;

  .btn {
    border-radius: 20rpx;
    margin-right: 24rpx;
    padding: 0 42rpx;
    font-size: 28rpx;
    background-color: #f0f0f0;
  }

  .btn.active {
    background-color: $theme-color-light;
    color: $theme-color;
  }

  .btn-hover {
    background-color: lighten($theme-color-light, 10%);
  }
}
</style>
