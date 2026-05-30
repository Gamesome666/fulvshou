<script setup>
import { onMounted } from 'vue';
import { useStaticRes } from '@/utils/tool.js';

const props = defineProps({
	text: {
		type: String,
		required: true
	},
	src: {
		type: String,
		required: true
	}
});
</script>

<template>
	<view class="user-list-item">
		<view class="icon-wrapper">
			<image class="icon" :src="src"></image>
		</view>
		<view class="txt">
			{{ text }}
		</view>
	</view>
</template>

<style lang="scss" scoped>
@import "@/common/style/base-mixin.scss";

.user-list-item {
	height: 100rpx;
	margin: 24rpx 0;
	display: flex;
	
	.icon-wrapper {
		width: 100rpx;
		height: 100rpx;
		margin-right: 80rpx;
		@include center;
		
		.icon {
			width: 78rpx;
			height: 78rpx;
		}
	}
	
	.txt {
		flex-grow: 1;
		line-height: 100rpx;
		font-size: 40rpx;
	}
}
</style>