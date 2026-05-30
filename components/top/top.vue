<script setup>
defineProps({
	showDate: {
		type: Boolean,
		default: false
	}
});
</script>

<template>
	<view class="top">
		<view class="user-image-wrapper">
			<image class="user-image" src="@/common/icon/user.png"></image>
		</view>
		<view class="date" v-if="showDate">
			<text>Today, June 15</text>
		</view>
		<view class="notice">
			<image class="icon" src="@/common/icon/notification.png" mode=""></image>
		</view>
	</view>
</template>

<style lang="scss" scoped>
@import "@/common/style/base-mixin.scss";

.top {
	height: 100rpx;
	display: flex;
	justify-content: space-between;
	margin: 10rpx 0;
}
.user-image-wrapper {
	width: 100rpx;
	height: 100%;
	@include center;
	
	.user-image {
		width: 80rpx;
		height: 80rpx;
	}
}

.date {
	display: flex;
	align-items: flex-end;
	font-size: 36rpx;
}

.notice {
	width: 100rpx;
	height: 100%;
	@include center;
	
	.icon {
		width: 50rpx;
		height: 50rpx;
	}
}
</style>