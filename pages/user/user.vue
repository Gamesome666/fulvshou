<script setup>
import { ref, watch, onMounted } from 'vue';
import { useStore } from '@/utils/store.js';
import gender from "/common/icon/gender.png";
import shield from "/common/icon/shield.png";
import users from "/common/icon/users.png";

const store = useStore();

const nickname = ref('用户');
const userGender = ref('未设置');
const guardians = ref(1);
const deviceCount = ref(1);
const deviceList = ref([]);

function syncFromStore() {
  const user = store.state.user;
  nickname.value = user.nickname;
  userGender.value = user.gender;
  guardians.value = user.guardians;
  deviceCount.value = store.state.devices.length;
  deviceList.value = store.state.devices.map(d => ({ id: d.id, name: d.name, online: d.online }));
}

watch(() => store.state.user, () => {
  syncFromStore();
}, { deep: true });

watch(() => store.state.devices, () => {
  syncFromStore();
}, { deep: true });

onMounted(() => {
  syncFromStore();
});
</script>

<template>
  <view class="user-page">
    <!-- 用户信息 -->
    <view class="user-info">
      <view class="user-image">
        <view class="image">
          <image class="image" src="/common/icon/user.png"></image>
        </view>
        <view class="edit-wrapper">
          <image class="edit" src="/common/icon/camera.png"></image>
        </view>
      </view>
      <text class="user-name">{{ nickname }}</text>
    </view>

    <!-- 用户属性列表 -->
    <view class="info-list">
      <view class="info-item">
        <view class="icon-wrapper">
          <image class="icon" :src="gender"></image>
        </view>
        <view class="content">
          <text class="label">性别</text>
          <text class="value">{{ userGender }}</text>
        </view>
      </view>

      <view class="info-item">
        <view class="icon-wrapper">
          <image class="icon" :src="shield"></image>
        </view>
        <view class="content">
          <text class="label">主要守护人</text>
          <text class="value">{{ guardians }} 人</text>
        </view>
      </view>

      <view class="info-item">
        <view class="icon-wrapper">
          <image class="icon" :src="users"></image>
        </view>
        <view class="content">
          <text class="label">设备数</text>
          <text class="value">{{ deviceCount }} 台设备</text>
        </view>
      </view>
    </view>

    <!-- 绑定设备 -->
    <view class="device-section">
      <main-title title="绑定的设备" subTitle="全部" />
      <view class="device-list">
        <view class="device-item" v-for="device in deviceList" :key="device.id">
          <view class="device-left">
            <view :class="['dot', device.online ? 'online' : 'offline']"></view>
            <text class="device-name">{{ device.name }}</text>
          </view>
          <text class="device-status">{{ device.online ? '在线' : '离线' }}</text>
        </view>
      </view>
    </view>

    <!-- 底部按钮 -->
    <view class="btn-group">
      <button class="add-device btn" hover-class="add-device-active">
        添加设备
      </button>
      <button class="del-device btn" hover-class="del-device-active">
        删除设备
      </button>
    </view>

    <xiaohua-agent />
  </view>
</template>

<style lang="scss" scoped>
@import "../../common/style/base-mixin.scss";

.user-page {
  margin: 0 30rpx;
}

.user-info {
  padding: 60rpx 0;
  @include center;
  flex-direction: column;

  .user-image {
    width: 200rpx;
    height: 200rpx;
    position: relative;

    .image {
      width: 100%;
      height: 100%;
      border-radius: 50%;
      overflow: hidden;
      background-color: #2A82E4;
    }

    .edit-wrapper {
      width: 80rpx;
      height: 80rpx;
      border-radius: 50%;
      background-color: #30BAA1;
      position: absolute;
      right: 0;
      bottom: 0;
      @include center;

      .edit {
        width: 46rpx;
        height: 46rpx;
      }
    }
  }

  .user-name {
    margin-top: 40rpx;
    font-size: 48rpx;
    font-weight: bold;
  }
}

.info-list {
  margin-bottom: 40rpx;

  .info-item {
    height: 120rpx;
    display: flex;
    align-items: center;
    background-color: #fff;
    border-radius: 20rpx;
    margin-bottom: 16rpx;
    padding: 0 30rpx;

    .icon-wrapper {
      width: 80rpx;
      height: 80rpx;
      display: flex;
      align-items: center;
      justify-content: center;
      margin-right: 30rpx;

      .icon {
        width: 60rpx;
        height: 60rpx;
      }
    }

    .content {
      flex: 1;
      display: flex;
      justify-content: space-between;
      align-items: center;

      .label {
        font-size: 32rpx;
        color: #333;
      }

      .value {
        font-size: 28rpx;
        color: #999;
      }
    }
  }
}

.device-section {
  margin-bottom: 300rpx;

  .device-list {
    margin-top: 20rpx;

    .device-item {
      display: flex;
      justify-content: space-between;
      align-items: center;
      background-color: #fff;
      border-radius: 16rpx;
      padding: 30rpx;
      margin-bottom: 16rpx;

      .device-left {
        display: flex;
        align-items: center;

        .dot {
          width: 16rpx;
          height: 16rpx;
          border-radius: 50%;
          margin-right: 16rpx;

          &.online { background-color: #30BAA1; }
          &.offline { background-color: #ccc; }
        }

        .device-name {
          font-size: 30rpx;
        }
      }

      .device-status {
        font-size: 26rpx;
        color: #999;
      }
    }
  }
}

.btn-group {
  width: 100%;
  position: fixed;
  left: 0;
  right: 0;
  bottom: 100rpx;
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: 30rpx 30rpx;
  background-color: rgba(255, 255, 255, 0.95);

  .btn {
    width: 100%;
    padding: 20rpx 0;
    border-radius: 20rpx;
    color: #fff;
    font-size: 32rpx;
    margin-bottom: 16rpx;
  }

  .add-device {
    background-color: #FF7443;
  }

  .add-device-active {
    background-color: darken(#FF7443, 10%);
    color: #eee;
  }

  .del-device {
    background-color: #DD5959;
  }

  .del-device-active {
    background-color: darken(#DD5959, 10%);
    color: #eee;
  }
}
</style>
