<script setup>
import { ref, watch, onMounted } from 'vue';
import { useStore } from '@/utils/store.js';
import { getHeartRateClass, getTempClass } from '@/utils/tool.js';

const store = useStore();
const searchContent = ref('');

// 设备状态数据
const heartRate = ref(72);
const temperature = ref(36.5);
const status = ref('正常');
const deviceName = ref('健康手环-01');
const online = ref(true);
const lastUpdate = ref('');

// 格式化时间
function formatTime(ts) {
  const d = new Date(ts);
  const h = String(d.getHours()).padStart(2, '0');
  const m = String(d.getMinutes()).padStart(2, '0');
  const s = String(d.getSeconds()).padStart(2, '0');
  return `${h}:${m}:${s}`;
}

// 数据同步：从 store 拷贝到本地 ref
function syncFromStore() {
  const data = store.state.deviceData;
  heartRate.value = data.heartRate;
  temperature.value = data.temperature;
  status.value = data.status;
  deviceName.value = data.deviceName;
  online.value = data.online;
  lastUpdate.value = formatTime(data.timestamp);
}

// 响应式监听 store 变化
watch(() => store.state.deviceData, () => {
  syncFromStore();
}, { deep: true });

onMounted(() => {
  store.connectWebSocket();
  store.fetchLatestData();
  syncFromStore();
});
</script>

<template>
  <view class="main-page">
    <top />

    <view class="search-box">
      <uni-search-bar v-model="searchContent" placeholder="搜索设备"></uni-search-bar>
    </view>

    <!-- 设备状态概览 -->
    <view class="device-box">
      <main-title title="设备状态" :subTitle="online ? '在线' : '离线'" />
      <view class="menu">
        <view class="menu-item">
          <view class="icon-bg" style="background: #ffe5dc;">
            <image class="icon" src="@/common/icon/heart.png"></image>
          </view>
          <text class="describe">心率</text>
          <text class="value" :class="getHeartRateClass(heartRate)">{{ heartRate }}</text>
        </view>
        <view class="menu-item">
          <view class="icon-bg" style="background: #d8f2ed;">
            <image class="icon" src="@/common/icon/temperature.png"></image>
          </view>
          <text class="describe">体温</text>
          <text class="value" :class="getTempClass(temperature)">{{ temperature }}°C</text>
        </view>
        <view class="menu-item">
          <view class="icon-bg" style="background: #d3f2fc;">
            <image class="icon" src="@/common/icon/status.png"></image>
          </view>
          <text class="describe">状态</text>
          <text class="value">{{ status }}</text>
        </view>
        <view class="menu-item">
          <view class="icon-bg" style="background: #dce4ff;">
            <image class="icon" src="@/common/icon/position.png"></image>
          </view>
          <text class="describe">位置</text>
          <text class="value">已连接</text>
        </view>
      </view>
    </view>

    <!-- 详细数据卡片 -->
    <view class="detail-box">
      <view class="detail-item">
        <main-title title="心率" />
        <view class="data-card">
          <view class="card-value">
            <text class="big-num" :class="getHeartRateClass(heartRate)">{{ heartRate }}</text>
            <text class="unit">BPM</text>
          </view>
          <view class="card-range">
            <text class="range-text">正常范围: 60-100 BPM</text>
          </view>
        </view>
      </view>

      <view class="detail-item">
        <main-title title="体温" />
        <view class="data-card">
          <view class="card-value">
            <text class="big-num" :class="getTempClass(temperature)">{{ temperature }}</text>
            <text class="unit">°C</text>
          </view>
          <view class="card-range">
            <text class="range-text">正常范围: 36.0-37.3°C</text>
          </view>
        </view>
      </view>

      <view class="detail-item">
        <main-title title="设备" />
        <view class="data-card device-card">
          <view class="device-row">
            <text class="label">设备名称</text>
            <text class="val">{{ deviceName }}</text>
          </view>
          <view class="device-row">
            <text class="label">在线状态</text>
            <text class="val" :class="online ? 'online' : 'offline'">{{ online ? '在线' : '离线' }}</text>
          </view>
          <view class="device-row">
            <text class="label">最后更新</text>
            <text class="val">{{ lastUpdate }}</text>
          </view>
        </view>
      </view>
    </view>
  </view>
</template>

<style lang="scss" scoped>
@import "@/common/style/base-mixin.scss";

.main-page {
  margin: 0 30rpx;
}

.search-box {
  height: 100rpx;
  margin: 50rpx 0;

  .uni-searchbar {
    height: 100rpx;
    padding: 10px 0;
  }
}

.device-box {
  .menu {
    margin: 64rpx 0 80rpx 0;
    display: flex;
    justify-content: space-between;

    .menu-item {
      height: 200rpx;
      width: 140rpx;
      display: flex;
      flex-direction: column;
      align-items: center;

      .icon-bg {
        width: 120rpx;
        height: 120rpx;
        margin-bottom: 16rpx;
        border-radius: 50%;
        @include center;

        .icon {
          height: 80rpx;
          width: 80rpx;
        }
      }

      .describe {
        font-size: 26rpx;
        color: #999;
      }

      .value {
        font-size: 28rpx;
        font-weight: bold;
        margin-top: 4rpx;

        &.normal { color: #30BAA1; }
        &.high { color: #ff4444; }
        &.low { color: #4488ff; }
      }
    }
  }
}

.detail-box {
  .detail-item {
    margin-bottom: 30rpx;

    .data-card {
      height: 200rpx;
      margin-top: 20rpx;
      background-color: #fff;
      border-radius: 20rpx;
      padding: 30rpx;
      display: flex;
      flex-direction: column;
      justify-content: center;
      box-shadow: 0 4rpx 20rpx rgba(0, 0, 0, 0.05);

      .card-value {
        display: flex;
        align-items: baseline;

        .big-num {
          font-size: 72rpx;
          font-weight: bold;
          margin-right: 16rpx;

          &.normal { color: #30BAA1; }
          &.high { color: #ff4444; }
          &.low { color: #4488ff; }
        }

        .unit {
          font-size: 32rpx;
          color: #999;
        }
      }

      .card-range {
        margin-top: 16rpx;

        .range-text {
          font-size: 24rpx;
          color: #bbb;
        }
      }
    }

    .device-card {
      height: auto;
      padding: 30rpx;

      .device-row {
        display: flex;
        justify-content: space-between;
        padding: 16rpx 0;
        border-bottom: 1rpx solid #f0f0f0;

        &:last-child {
          border-bottom: none;
        }

        .label {
          font-size: 28rpx;
          color: #999;
        }

        .val {
          font-size: 28rpx;
          color: #333;

          &.online { color: #30BAA1; }
          &.offline { color: #ff4444; }
        }
      }
    }
  }
}
</style>
