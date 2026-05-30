<script setup>
import { ref, watch, onMounted, computed } from 'vue';
import { useStore } from '@/utils/store.js';
import { getHeartRateClass, getTempClass } from '@/utils/tool.js';

const store = useStore();
const week = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];

// 当前选中日期
const activeIndex = ref(3);

// 实时数据
const heartRate = ref(72);
const temperature = ref(36.5);
const status = ref('正常');
const battery = ref(85);

// 历史数据
const history = ref([]);

// 生成日期数字
function getDayNum(offset) {
  const d = new Date();
  d.setDate(d.getDate() - (3 - offset));
  return d.getDate();
}

// 心率平均值
const avgHeartRate = computed(() => {
  if (history.value.length === 0) return heartRate.value;
  const sum = history.value.reduce((a, b) => a + b.heartRate, 0);
  return Math.round(sum / history.value.length);
});

// 体温平均值（返回数字类型，保持与 avgHeartRate 一致）
const avgTemperature = computed(() => {
  if (history.value.length === 0) return temperature.value;
  const sum = history.value.reduce((a, b) => a + b.temperature, 0);
  return parseFloat((sum / history.value.length).toFixed(1));
});

// 数据同步：从 store 拷贝到本地 ref
function syncFromStore() {
  const data = store.state.deviceData;
  heartRate.value = data.heartRate;
  temperature.value = data.temperature;
  status.value = data.status;
  battery.value = data.battery;
  history.value = [...store.state.history];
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
  <view class="data-page">
    <top showDate />

    <!-- 日期选择栏 -->
    <view class="date-bar">
      <view
        v-for="i in 7"
        :key="i"
        :class="['date-bar-item', { active: i - 1 === activeIndex }]"
        @click="activeIndex = i - 1"
      >
        <text class="week">{{ week[(i - 1) % 7] }}</text>
        <text class="num">{{ getDayNum(i - 1) }}</text>
      </view>
    </view>

    <!-- 数据总览 -->
    <view class="data-overall">
      <view class="list">
        <view class="list-item">
          <image class="icon" src="@/common/icon/heart.png"></image>
          <view class="info">
            <text class="txt">心率</text>
            <text class="val" :class="getHeartRateClass(heartRate)">{{ heartRate }} BPM</text>
          </view>
        </view>
        <view class="list-item">
          <image class="icon" src="@/common/icon/temperature.png"></image>
          <view class="info">
            <text class="txt">体温</text>
            <text class="val" :class="getTempClass(temperature)">{{ temperature }}°C</text>
          </view>
        </view>
        <view class="list-item">
          <image class="icon" src="@/common/icon/status.png"></image>
          <view class="info">
            <text class="txt">状态</text>
            <text class="val">{{ status }}</text>
          </view>
        </view>
      </view>

      <!-- 简易趋势图 -->
      <view class="mini-chart">
        <view class="chart-title">心率趋势</view>
        <view class="chart-bars">
          <view
            v-for="(item, idx) in history.slice(-8)"
            :key="idx"
            class="bar-item"
          >
            <view
              class="bar"
              :style="{ height: ((item.heartRate - 40) / 80 * 100) + '%' }"
              :class="getHeartRateClass(item.heartRate)"
            ></view>
          </view>
        </view>
      </view>
    </view>

    <!-- 详细数据 -->
    <view class="detail-data">
      <view class="detail-item">
        <image class="icon" src="@/common/icon/heart.png"></image>
        <view class="data">
          <text class="value" :class="getHeartRateClass(heartRate)">{{ heartRate }}</text>
          <text class="unit">BPM</text>
        </view>
        <view class="extra">
          <text class="avg">平均 {{ avgHeartRate }} BPM</text>
        </view>
      </view>
      <view class="detail-item">
        <image class="icon" src="@/common/icon/temperature.png"></image>
        <view class="data">
          <text class="value" :class="getTempClass(temperature)">{{ temperature }}</text>
          <text class="unit">°C</text>
        </view>
        <view class="extra">
          <text class="avg">平均 {{ avgTemperature }}°C</text>
        </view>
      </view>
      <view class="detail-item">
        <image class="icon" src="@/common/icon/status.png"></image>
        <view class="data">
          <text class="value">{{ status }}</text>
          <text class="unit">{{ battery }}%</text>
        </view>
        <view class="extra">
          <text class="avg">电量</text>
        </view>
      </view>
    </view>
  </view>
</template>

<style lang="scss" scoped>
.data-page {
  padding: 0 30rpx;
  background-color: #f3f4f4;
  &::before {
    display: table;
    content: '';
  }
}

.date-bar {
  display: grid;
  grid-template-columns: repeat(7, 1fr);
  grid-template-rows: 1fr;
  justify-items: center;
  align-items: center;
  padding: 40rpx 0 60rpx 0;

  .date-bar-item {
    width: 80rpx;
    height: 120rpx;
    display: flex;
    flex-direction: column;
    justify-content: space-around;
    align-items: center;
    border-radius: 25%;
    transition: all 0.3s;

    .week {
      color: #c0c0c0;
      font-size: 24rpx;
      z-index: 1;
    }

    .num {
      font-size: 32rpx;
      font-weight: bold;
      transition: transform 0.5s;
      z-index: 1;
    }

    &.active {
      position: relative;
      background-color: #ff7443;
      border-radius: 50%;

      .num {
        color: #fff;
        transform: translateY(0);
      }

      .week {
        color: rgba(255, 255, 255, 0.8);
      }
    }
  }
}

.data-overall {
  display: flex;
  justify-content: space-between;
  align-items: stretch;
  background-color: #fff;
  border-radius: 20rpx;
  padding: 30rpx;

  .list {
    display: flex;
    flex-direction: column;
    justify-content: space-evenly;
    flex: 1;

    .list-item {
      height: 100rpx;
      display: flex;
      align-items: center;

      .icon {
        width: 60rpx;
        height: 60rpx;
        margin-right: 30rpx;
      }

      .info {
        display: flex;
        flex-direction: column;

        .txt {
          font-size: 24rpx;
          color: #999;
        }

        .val {
          font-size: 32rpx;
          font-weight: bold;

          &.normal { color: #30BAA1; }
          &.high { color: #ff4444; }
          &.low { color: #4488ff; }
        }
      }
    }
  }

  .mini-chart {
    width: 240rpx;
    display: flex;
    flex-direction: column;
    align-items: center;

    .chart-title {
      font-size: 24rpx;
      color: #999;
      margin-bottom: 16rpx;
    }

    .chart-bars {
      flex: 1;
      display: flex;
      align-items: flex-end;
      gap: 8rpx;
      width: 100%;

      .bar-item {
        flex: 1;
        height: 180rpx;
        display: flex;
        align-items: flex-end;

        .bar {
          width: 100%;
          border-radius: 8rpx 8rpx 0 0;
          transition: height 0.5s;
          min-height: 20rpx;

          &.normal { background-color: #30BAA1; }
          &.high { background-color: #ff4444; }
          &.low { background-color: #4488ff; }
        }
      }
    }
  }
}

.detail-data {
  margin-top: 40rpx;
  padding-bottom: 40rpx;

  .detail-item {
    height: 160rpx;
    background-color: #fff;
    border-radius: 30rpx;
    margin-top: 24rpx;
    display: flex;
    align-items: center;
    padding: 0 30rpx;

    .icon {
      width: 70rpx;
      height: 70rpx;
    }

    .data {
      flex: 1;
      padding-left: 30rpx;

      .value {
        font-size: 48rpx;
        font-weight: bold;
        margin-right: 16rpx;

        &.normal { color: #30BAA1; }
        &.high { color: #ff4444; }
        &.low { color: #4488ff; }
      }

      .unit {
        font-size: 28rpx;
        color: #999;
      }
    }

    .extra {
      .avg {
        font-size: 24rpx;
        color: #bbb;
      }
    }
  }
}
</style>
