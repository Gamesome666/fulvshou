<script setup>

</script>

<template>
	<view class="login-view">
		<view class="main">
			<view class="logo">logo</view>
			<text class="welcome txt">欢迎使用</text>
			<text class="title txt">福禄寿</text>
		</view>
		<view class="foot">
			<button
				class="login-btn btn"
				hover-class="login-active"
			>
				登录
			</button>
			<button
				class="register-btn btn"
				hover-class="register-active"
			>
				注册
			</button>
		</view>
		<xiaohua-agent />
	</view>
</template>

<style lang="scss" scoped>
@import "../../common/style/base-variable.scss";
@import "../../common/style/base-mixin.scss";

/* #ifdef H5 */
uni-page-body {
	height: 100%;
}
.login-view {
	height: 100%;
}
/* #endif */

/* #ifdef MP */
.login-view {
	height: 100vh;
}
/* #endif */

.main {
	height: 65%;
	@include center;
	flex-direction: column;
	
	.logo {
		width: 240rpx;
		height: 240rpx;
		border-radius: 46rpx;
		overflow: hidden;
		background-color: #C8DBFD;
		margin-top: 220rpx;
	}
	
	.txt {
		font-size: 46rpx;
	}
	
	.welcome {
		margin-top: 98rpx;
	}
	
	.title {
		margin-top: 28rpx;
	}
}

.foot {
	height: 35%;
	@include center;
	flex-direction: column;
	
	.btn {
		width: 86%;
		border-radius: 20rpx;
		font-size: 36rpx;
	}
	
	.login-btn {
		color: $theme-color-light;
		background-color: $theme-color;
	}
	
	.login-active {
		background-color: darken($theme-color, 10%);
	}
	
	.register-btn {
		color: $theme-color;
		background-color: $theme-color-light;
		margin-top: 54rpx;
	}
	
	.register-active {
		background-color: lighten($theme-color-light, 10%);
	}
}
</style>