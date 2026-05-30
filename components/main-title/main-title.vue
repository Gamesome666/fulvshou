<script setup>
defineProps({
	title: {
		type: String,
		required: true
	},
	subTitle: {
		type: String,
		default: "更多"
	}
});
</script>

<template>
	<view class="main-title">
		<text class="title">{{ title }}</text>
		<text class="sub-title">{{ subTitle }}</text>
	</view>
</template>

<style lang="scss" scoped>
.main-title {
	display: flex;
	align-items: flex-end;
	justify-content: space-between;
	.title{
		font-weight: bold;
		font-size: 36rpx;
	}
	.sub-title {
		color: #b7bbc1;
		font-size: 28rpx;
	}
}
</style>