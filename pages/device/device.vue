<script setup>
import { ref, watch, onMounted } from 'vue';
import { useStore } from '@/utils/store.js';

const store = useStore();
const current = ref(0);

function onClickItem(e) {
  current.value = e.currentIndex;
}

// 设备数据（从 store 同步）
const devices = ref(store.state.devices.map(d => ({ ...d, heartRate: '--', temperature: '--' })));

// 默认设备数据，用于空值保护
const defaultDevice = { name: '未知设备', online: false, heartRate: '--', temperature: '--', battery: 0 };

// 安全获取设备数据
function getDevice(index) {
  return devices.value[index] || defaultDevice;
}

function syncFromStore() {
  const data = store.state.deviceData;
  const storeDevices = store.state.devices;
  // 同步设备列表
  devices.value = storeDevices.map(sd => {
    const existing = devices.value.find(d => d.id === sd.id) || {};
    return { ...existing, ...sd };
  });
  // 第一个设备同步实时数据
  if (devices.value.length > 0) {
    devices.value[0] = {
      ...devices.value[0],
      battery: data.battery,
      online: data.online,
      heartRate: data.heartRate,
      temperature: data.temperature,
      name: data.deviceName,
    };
  }
}

// 响应式监听 store 变化
watch(() => store.state.deviceData, () => {
  syncFromStore();
}, { deep: true });

watch(() => store.state.devices, () => {
  syncFromStore();
}, { deep: true });

onMounted(() => {
  store.connectWebSocket();
  syncFromStore();
});
</script>

<template>
  <view class="device-page">
    <top />
    <view class="margin-wrapper">
      <uni-segmented-control
        :current="current"
        :values="['设备一', '设备二', '更多设备']"
        style-type="text"
        active-color="#30BAA1"
        @clickItem="onClickItem"
      />
    </view>

    <!-- 设备一 -->
    <view v-show="current === 0" class="device-detail">
      <view class="device-header">
        <text class="device-name">{{ getDevice(0).name }}</text>
        <view :class="['status-dot', getDevice(0).online ? 'online' : 'offline']"></view>
        <text class="status-text">{{ getDevice(0).online ? '在线' : '离线' }}</text>
      </view>

      <view class="info-grid">
        <view class="info-card">
          <view class="card-icon" style="background: #ffe5dc;">
            <image class="icon" src="@/common/icon/heart.png"></image>
          </view>
          <text class="card-label">心率</text>
          <text class="card-value">{{ getDevice(0).heartRate }}</text>
          <text class="card-unit">BPM</text>
        </view>
        <view class="info-card">
          <view class="card-icon" style="background: #d8f2ed;">
            <image class="icon" src="@/common/icon/temperature.png"></image>
          </view>
          <text class="card-label">体温</text>
          <text class="card-value">{{ getDevice(0).temperature }}</text>
          <text class="card-unit">°C</text>
        </view>
      </view>

      <view class="battery-section">
        <text class="section-title">电量</text>
        <view class="battery-bar-wrapper">
          <view class="battery-bar">
            <view
              class="battery-fill"
              :style="{ width: getDevice(0).battery + '%' }"
              :class="{ low: getDevice(0).battery < 20 }"
            ></view>
          </view>
          <text class="battery-text">{{ getDevice(0).battery }}%</text>
        </view>
      </view>

      <button class="call-btn btn" hover-class="btn-active">
        📞 紧急呼叫
      </button>
      <button class="del-btn btn" hover-class="del-btn-active">
        删除设备
      </button>
    </view>

    <!-- 设备二 -->
    <view v-show="current === 1" class="device-detail">
      <view class="device-header">
        <text class="device-name">{{ getDevice(1).name }}</text>
        <view :class="['status-dot', getDevice(1).online ? 'online' : 'offline']"></view>
        <text class="status-text">{{ getDevice(1).online ? '在线' : '离线' }}</text>
      </view>

      <view class="info-grid">
        <view class="info-card disabled">
          <view class="card-icon" style="background: #f0f0f0;">
            <image class="icon" src="@/common/icon/heart.png"></image>
          </view>
          <text class="card-label">心率</text>
          <text class="card-value">{{ getDevice(1).heartRate }}</text>
          <text class="card-unit">BPM</text>
        </view>
        <view class="info-card disabled">
          <view class="card-icon" style="background: #f0f0f0;">
            <image class="icon" src="@/common/icon/temperature.png"></image>
          </view>
          <text class="card-label">体温</text>
          <text class="card-value">{{ getDevice(1).temperature }}</text>
          <text class="card-unit">°C</text>
        </view>
      </view>

      <view class="battery-section">
        <text class="section-title">电量</text>
        <view class="battery-bar-wrapper">
          <view class="battery-bar">
            <view class="battery-fill" :style="{ width: getDevice(1).battery + '%' }"></view>
          </view>
          <text class="battery-text">{{ getDevice(1).battery }}%</text>
        </view>
      </view>

      <view class="offline-tip">
        <text>设备离线，暂无数据</text>
      </view>

      <button class="del-btn btn" hover-class="del-btn-active">
        删除设备
      </button>
    </view>

    <!-- 更多设备 -->
    <view v-show="current === 2" class="device-list">
      <view class="device-list-item" v-for="device in devices" :key="device.id">
        <view class="item-left">
          <view :class="['status-dot', device.online ? 'online' : 'offline']"></view>
          <text class="item-name">{{ device.name }}</text>
        </view>
        <view class="item-right">
          <text class="item-battery">{{ device.battery }}%</text>
        </view>
      </view>
    </view>
  </view>
</template>

<style lang="scss" scoped>
@import "../../common/style/base-variable.scss";

.device-page {
  margin: 0 30rpx;
  &::before {
    content: '';
    display: table;
  }
}

.margin-wrapper {
  margin: 32rpx 0 20rpx 0;
}

.device-detail {
  .device-header {
    display: flex;
    align-items: center;
    padding: 30rpx 0;

    .device-name {
      font-size: 40rpx;
      font-weight: bold;
      margin-right: 20rpx;
    }

    .status-dot {
      width: 16rpx;
      height: 16rpx;
      border-radius: 50%;
      margin-right: 10rpx;

      &.online { background-color: #30BAA1; }
      &.offline { background-color: #ccc; }
    }

    .status-text {
      font-size: 26rpx;
      color: #999;
    }
  }

  .info-grid {
    display: flex;
    gap: 20rpx;
    margin-bottom: 30rpx;

    .info-card {
      flex: 1;
      background-color: #fff;
      border-radius: 20rpx;
      padding: 30rpx;
      display: flex;
      flex-direction: column;
      align-items: center;
      box-shadow: 0 4rpx 16rpx rgba(0, 0, 0, 0.05);

      &.disabled {
        opacity: 0.5;
      }

      .card-icon {
        width: 100rpx;
        height: 100rpx;
        border-radius: 50%;
        display: flex;
        align-items: center;
        justify-content: center;
        margin-bottom: 16rpx;

        .icon {
          width: 60rpx;
          height: 60rpx;
        }
      }

      .card-label {
        font-size: 24rpx;
        color: #999;
      }

      .card-value {
        font-size: 56rpx;
        font-weight: bold;
        color: #333;
      }

      .card-unit {
        font-size: 24rpx;
        color: #bbb;
      }
    }
  }

  .battery-section {
    background-color: #fff;
    border-radius: 20rpx;
    padding: 30rpx;
    margin-bottom: 30rpx;

    .section-title {
      font-size: 28rpx;
      color: #999;
      margin-bottom: 20rpx;
      display: block;
    }

    .battery-bar-wrapper {
      display: flex;
      align-items: center;
      gap: 20rpx;

      .battery-bar {
        flex: 1;
        height: 24rpx;
        background-color: #f0f0f0;
        border-radius: 12rpx;
        overflow: hidden;

        .battery-fill {
          height: 100%;
          background-color: #30BAA1;
          border-radius: 12rpx;
          transition: width 0.5s;

          &.low {
            background-color: #ff4444;
          }
        }
      }

      .battery-text {
        font-size: 28rpx;
        font-weight: bold;
        color: #333;
        min-width: 80rpx;
      }
    }
  }

  .offline-tip {
    text-align: center;
    padding: 40rpx;
    color: #ccc;
    font-size: 28rpx;
  }

  .btn {
    border-radius: 20rpx;
    padding: 10rpx;
    margin-bottom: 20rpx;
  }

  .call-btn {
    background-color: $theme-color-light;
    color: $theme-color;
  }

  .del-btn {
    background-color: #F6D6D6;
    color: #DD5959;
  }

  .btn-active {
    background-color: darken($theme-color-light, 10%);
  }

  .del-btn-active {
    background-color: darken(#F6D6D6, 10%);
  }
}

.device-list {
  .device-list-item {
    display: flex;
    justify-content: space-between;
    align-items: center;
    background-color: #fff;
    border-radius: 20rpx;
    padding: 30rpx;
    margin-bottom: 20rpx;

    .item-left {
      display: flex;
      align-items: center;

      .status-dot {
        width: 16rpx;
        height: 16rpx;
        border-radius: 50%;
        margin-right: 16rpx;

        &.online { background-color: #30BAA1; }
        &.offline { background-color: #ccc; }
      }

      .item-name {
        font-size: 32rpx;
      }
    }

    .item-right {
      .item-battery {
        font-size: 28rpx;
        color: #999;
      }
    }
  }
}
</style>
